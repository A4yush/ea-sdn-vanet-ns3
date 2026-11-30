/* AODV Baseline VANET — v9
 *
 * If someone wants to use sumo validation please, generate .tcl from osm
 * Corridor scenario (--junction=corridor):
 *   - 8000m x 30m corridor (Kalanki-Koteshwor)
 *   - 9 RSUs spaced 1km apart at x = 0, 1000, ..., 8000m
 *   - Densities: low=30, medium=75, high=150 vehicles
 *   - Speeds: 30-60 km/h (8.33-16.67 m/s)
 *   - TX power 23 dBm + path loss exp 2.4 + ref loss 40 -> ~500m range
 *   - Each vehicle reports to nearest RSU based on initial position
 */

#include "ns3/core-module.h"
#include "ns3/network-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/wifi-module.h"
#include "ns3/aodv-module.h"
#include "ns3/applications-module.h"
#include "ns3/ns2-mobility-helper.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/config.h"

#include <fstream>
#include <iostream>
#include <iomanip>
#include <vector>
#include <numeric>
#include <cmath>
#include <random>
#include <cstring>
#include <cstdlib>

using namespace ns3;
NS_LOG_COMPONENT_DEFINE("AodvVanet");

// ====== Per-node TX counter and global control counter ======
static std::vector<uint64_t> g_nodeTxAll;
static uint64_t g_totalCtrl = 0;
static const uint32_t kSumoDefaultVeh = 599;  // full Kathmandu SUMO trace

// PhyTxBegin trace - no copies, no header parsing
void PhyTxTrace(std::string context, Ptr<const Packet> p, double /*txPowerW*/)
{
    // Fast node ID extraction
    const char* nl = strstr(context.c_str(), "/NodeList/");
    if (!nl) return;
    uint32_t nid = (uint32_t)atoi(nl + 10);
    if (nid < g_nodeTxAll.size()) g_nodeTxAll[nid]++;
    // Size heuristic: at PHY layer, control packets are < 290 bytes
    // (V2V data ~308B, V2I data ~558B; AODV/OLSR ctrl typically < 200B)
    if (p->GetSize() < 290) g_totalCtrl++;
}

struct JCfg {
    double len, wid, sMin, sMax;
    uint32_t nRsu;
    bool corridor;
    double txPower;
    double plossExp;
    double plossRef;
};

JCfg GetJ(const std::string &j) {
    if (j=="kalanki")     return {600,  40, 4.2,  13.9,  1, false, 20.0, 2.7, 46.67};
    if (j=="maharajgunj") return {500,  35, 4.2,  11.1,  1, false, 20.0, 2.7, 46.67};
    if (j=="koteshwor")   return {700,  45, 5.6,  16.7,  1, false, 20.0, 2.7, 46.67};
    if (j=="corridor")    return {8000, 30, 8.33, 16.67, 9, true,  23.0, 2.4, 40.0};
    return                       {700,  45, 5.6,  16.7,  1, false, 20.0, 2.7, 46.67};
}


// Kathmandu junction coordinates in SUMO-projected XY (UTM zone 45 + netOffset)
// Derived from OpenStreetMap + kathmandu.net.xml projection parameters
struct SumoLoc { double x, y; };
SumoLoc GetSumoJunction(const std::string& j) {
    if (j == "kalanki")     return {1077.7,  4879.9};
    if (j == "maharajgunj") return {7153.4,  9695.7};
    if (j == "koteshwor")   return {7745.3,  3134.4};
    if (j == "corridor")    return {4411.5,  4007.1}; // midpoint Kalanki-Koteshwor
    return {4411.5, 4007.1};
}

int main(int argc, char *argv[])
{
    std::string junction="kalanki", density="low", outDir="./";
    double simTime=200; uint32_t seed=1;
    double batteryJ = 15.0;
    double idlePower = 0.050;
    double activePower = 1.254;
    double packetDurationUs = 500;
    double rxMultiplier = 0.20;

    CommandLine cmd;
    cmd.AddValue("junction","",junction); cmd.AddValue("density","",density);
    cmd.AddValue("simTime","",simTime); cmd.AddValue("seed","",seed);
    cmd.AddValue("outDir","",outDir);
    cmd.AddValue("batteryJ","",batteryJ);
    std::string useSumoTrace = "";
    std::string sumoJunction = "kalanki";
    double sumoFilterRadius = 400.0;  // m - keep vehicles within this of junction at t=0
    cmd.AddValue("useSumoTrace", "Path to SUMO NS-2 mobility .tcl (optional validation mode)", useSumoTrace);
    cmd.AddValue("sumoJunction", "Junction name for SUMO mode: kalanki|maharajgunj|koteshwor|corridor", sumoJunction);
    cmd.AddValue("sumoFilterRadius", "Filter radius in meters around junction centre (SUMO mode)", sumoFilterRadius);

    uint32_t userNVeh = 0;  // 0 = use scenario defaults
    cmd.AddValue("nVeh", "Override vehicle count (0=default; must match trace file in SUMO mode)", userNVeh);

    cmd.Parse(argc,argv);
    RngSeedManager::SetSeed(seed); RngSeedManager::SetRun(seed);

    JCfg jc = GetJ(junction);
    uint32_t nVeh;
    if (jc.corridor) {
        if (density=="low")         nVeh = 30;
        else if (density=="medium") nVeh = 75;
        else                        nVeh = 150;
    } else {
        if (density=="low")         nVeh = 20;
        else if (density=="medium") nVeh = 50;
        else                        nVeh = 100;
    }

        // SUMO mode: default is the full Kathmandu trace (599 vehicles); --nVeh overrides.
    // The highest node ID in the trace is checked and a warning is printed on mismatch.
    if (!useSumoTrace.empty()) {
        nVeh = (userNVeh > 0) ? userNVeh : kSumoDefaultVeh;
        NS_LOG_UNCOND("  [SUMO] nVeh = " << nVeh << (userNVeh > 0 ? " (--nVeh override)" : " (default for SUMO trace)"));
        std::ifstream tf(useSumoTrace);
        uint32_t maxId = 0;
        std::string line;
        while (std::getline(tf, line)) {
            size_t p = line.find("$node_(");
            if (p == std::string::npos) continue;
            size_t q = line.find(')', p + 7);
            if (q == std::string::npos) continue;
            uint32_t id = (uint32_t)std::atoi(line.substr(p + 7, q - p - 7).c_str());
            if (id > maxId) maxId = id;
        }
        if (maxId + 1 != nVeh)
            NS_LOG_UNCOND("  [SUMO][WARN] trace has " << (maxId + 1) << " node IDs but nVeh=" << nVeh
                          << " - check the trace file or pass --nVeh");
    } else if (userNVeh > 0) {
        nVeh = userNVeh;
        NS_LOG_UNCOND("  [USER] nVeh override: " << nVeh);
    }
    g_nodeTxAll.assign(nVeh + jc.nRsu + 4, 0);
    g_totalCtrl = 0;

    NS_LOG_UNCOND("=== AODV | "<<junction<<" | "<<density<<" ("<<nVeh<<" veh, "<<jc.nRsu<<" RSU) | T="<<simTime<<"s ===");

    NodeContainer vN, rN, aN;
    vN.Create(nVeh);
    rN.Create(jc.nRsu);
    aN.Add(vN);
    aN.Add(rN);

    // ===== WiFi =====
    WifiHelper wifi;
    wifi.SetStandard(WIFI_STANDARD_80211p);
    wifi.SetRemoteStationManager("ns3::ConstantRateWifiManager",
        "DataMode",    StringValue("OfdmRate6MbpsBW10MHz"),
        "ControlMode", StringValue("OfdmRate3MbpsBW10MHz"));
    YansWifiChannelHelper ch;
    ch.SetPropagationDelay("ns3::ConstantSpeedPropagationDelayModel");
    ch.AddPropagationLoss("ns3::LogDistancePropagationLossModel",
        "Exponent",      DoubleValue(jc.plossExp),
        "ReferenceLoss", DoubleValue(jc.plossRef));
    YansWifiPhyHelper ph;
    ph.SetChannel(ch.Create());
    ph.Set("TxPowerStart",  DoubleValue(jc.txPower));
    ph.Set("TxPowerEnd",    DoubleValue(jc.txPower));
    ph.Set("RxSensitivity", DoubleValue(-82.0));
    WifiMacHelper mc;
    mc.SetType("ns3::AdhocWifiMac");
    NetDeviceContainer vD = wifi.Install(ph, mc, vN);
    NetDeviceContainer rD = wifi.Install(ph, mc, rN);
    NetDeviceContainer aD;
    aD.Add(vD);
    aD.Add(rD);

    // ===== AODV with memory tuning =====
    AodvHelper aodv;
    if (jc.corridor) {
        // Aggressive settings for 150-vehicle network
        aodv.Set("HelloInterval",      TimeValue(Seconds(2)));
        aodv.Set("RreqRetries",        UintegerValue(2));
        aodv.Set("MaxQueueLen",        UintegerValue(16));
        aodv.Set("MaxQueueTime",       TimeValue(Seconds(8)));
        aodv.Set("ActiveRouteTimeout", TimeValue(Seconds(5)));
        aodv.Set("NetDiameter",        UintegerValue(25));
        aodv.Set("NodeTraversalTime",  TimeValue(MilliSeconds(20)));
        aodv.Set("PathDiscoveryTime",  TimeValue(Seconds(3)));
        aodv.Set("AllowedHelloLoss",   UintegerValue(2));
        aodv.Set("DestinationOnly",    BooleanValue(true));
        aodv.Set("GratuitousReply",    BooleanValue(false));
    } else {
        // Junction: similar memory tuning, slightly less aggressive
        aodv.Set("HelloInterval",      TimeValue(Seconds(2)));
        aodv.Set("RreqRetries",        UintegerValue(2));
        aodv.Set("MaxQueueLen",        UintegerValue(16));
        aodv.Set("MaxQueueTime",       TimeValue(Seconds(8)));
        aodv.Set("ActiveRouteTimeout", TimeValue(Seconds(5)));
        aodv.Set("NetDiameter",        UintegerValue(15));
        aodv.Set("NodeTraversalTime",  TimeValue(MilliSeconds(20)));
        aodv.Set("PathDiscoveryTime",  TimeValue(Seconds(3)));
        aodv.Set("AllowedHelloLoss",   UintegerValue(2));
        aodv.Set("DestinationOnly",    BooleanValue(true));
        aodv.Set("GratuitousReply",    BooleanValue(false));
    }

    InternetStackHelper inet;
    inet.SetRoutingHelper(aodv);
    inet.Install(aN);
    Ipv4AddressHelper ip;
    ip.SetBase("10.1.0.0", "255.255.0.0");
    Ipv4InterfaceContainer ifc = ip.Assign(aD);

    // Hook PhyTxBegin (cheap, no copies, no header parsing)
    Config::Connect("/NodeList/*/DeviceList/*/$ns3::WifiNetDevice/Phy/PhyTxBegin",
                    MakeCallback(&PhyTxTrace));

    // ===== Mobility =====
    MobilityHelper rm;
    Ptr<ListPositionAllocator> rp = CreateObject<ListPositionAllocator>();
    if (jc.corridor) {
        // 9 RSUs at x = 0, 1000, 2000, ..., 8000m
        for (uint32_t i = 0; i < jc.nRsu; i++) {
            rp->Add(Vector(i * 1000.0, jc.wid / 2, 5));
        }
    } else {
        rp->Add(Vector(jc.len/2, jc.wid/2, 5));
    }
    rm.SetPositionAllocator(rp);
    rm.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    // In SUMO mode we skip the default RSU mobility install here and set it
    // manually after Ns2MobilityHelper to avoid interaction between the two.
    if (useSumoTrace.empty()) {
        rm.Install(rN);
    }
    // SUMO: reposition RSUs to Kathmandu coordinates if in validation mode
    if (!useSumoTrace.empty()) {
        SumoLoc jl = GetSumoJunction(sumoJunction);
        if (jc.corridor) {
            // 9 RSUs along the Kalanki-Koteshwor line in SUMO coords
            SumoLoc k  = GetSumoJunction("kalanki");
            SumoLoc kt = GetSumoJunction("koteshwor");
            for (uint32_t i = 0; i < jc.nRsu; i++) {
                double t = (double)i / (jc.nRsu - 1);
                double rx = k.x + t * (kt.x - k.x);
                double ry = k.y + t * (kt.y - k.y);
                Ptr<ConstantPositionMobilityModel> cpm = CreateObject<ConstantPositionMobilityModel>();
                cpm->SetPosition(Vector(rx, ry, 5));
                rN.Get(i)->AggregateObject(cpm);
            }
        } else {
            // Single RSU at junction centre
            Ptr<ConstantPositionMobilityModel> cpm = CreateObject<ConstantPositionMobilityModel>();
            cpm->SetPosition(Vector(jl.x, jl.y, 5));
            rN.Get(0)->AggregateObject(cpm);
        }
        NS_LOG_UNCOND("  [SUMO] RSU(s) repositioned to " << sumoJunction << " coordinates");
    }

    if (useSumoTrace.empty()) {
        Ptr<ListPositionAllocator> vp = CreateObject<ListPositionAllocator>();
        for (uint32_t i = 0; i < nVeh; i++) {
            vp->Add(Vector((i + 0.5) * jc.len / nVeh, jc.wid/2 + ((i%3) - 1) * 5, 0));
        }
        Ptr<RandomRectanglePositionAllocator> wa = CreateObject<RandomRectanglePositionAllocator>();
        wa->SetAttribute("X", StringValue("ns3::UniformRandomVariable[Min=0|Max=" + std::to_string((int)jc.len) + "]"));
        wa->SetAttribute("Y", StringValue("ns3::UniformRandomVariable[Min=0|Max=" + std::to_string((int)jc.wid) + "]"));
        MobilityHelper vm;
        vm.SetPositionAllocator(vp);
        vm.SetMobilityModel("ns3::RandomWaypointMobilityModel",
            "Speed",             StringValue("ns3::UniformRandomVariable[Min=" + std::to_string(jc.sMin) + "|Max=" + std::to_string(jc.sMax) + "]"),
            "Pause",             StringValue("ns3::ConstantRandomVariable[Constant=0.5]"),
            "PositionAllocator", PointerValue(wa));
        vm.Install(vN);
    } else {
        // === SUMO validation mode ===
        NS_LOG_UNCOND("  [SUMO] Loading mobility trace: " << useSumoTrace);
        NS_LOG_UNCOND("  [SUMO] Junction: " << sumoJunction << "  filter radius: " << sumoFilterRadius << "m");
        Ns2MobilityHelper ns2(useSumoTrace);
        ns2.Install();
        // After Install, every node in NodeList has its mobility set from the trace.
        // sumoFilterRadius is a DIAGNOSTIC only: it reports how many vehicles start near the
        // junction at t=0, but all SUMO-trace vehicles stay active in the simulation.
        // (Excluding vehicles via a second AggregateObject segfaults because
        // Ns2MobilityHelper::Install() already aggregated a ConstantVelocityMobilityModel.)
        SumoLoc jl = GetSumoJunction(sumoJunction);
        uint32_t inRange = 0;
        for (uint32_t i = 0; i < vN.GetN(); i++) {
            Ptr<MobilityModel> m = vN.Get(i)->GetObject<MobilityModel>();
            if (!m) continue;
            Vector p = m->GetPosition();
            double dx = p.x - jl.x, dy = p.y - jl.y;
            double d = std::sqrt(dx*dx + dy*dy);
            if (d <= sumoFilterRadius) inRange++;
        }
        NS_LOG_UNCOND("  [SUMO] Vehicles within " << sumoFilterRadius
                      << "m of " << sumoJunction << " at t=0: " << inRange << "/" << vN.GetN());
    }

    // ===== Traffic =====
    uint16_t p1 = 5000;
    // Install PacketSink on each RSU
    for (uint32_t r = 0; r < jc.nRsu; r++) {
        PacketSinkHelper sk("ns3::UdpSocketFactory",
                            InetSocketAddress(Ipv4Address::GetAny(), p1));
        sk.Install(rN.Get(r)).Start(Seconds(0.5));
    }
    // V2I: each vehicle sends to nearest RSU
    for (uint32_t i = 0; i < nVeh; i++) {
        uint32_t rsuIdx = 0;
        if (jc.corridor) {
            double initX = (i + 0.5) * jc.len / nVeh;
            int idx = (int)(initX / 1000.0 + 0.5);
            if (idx < 0) idx = 0;
            if (idx >= (int)jc.nRsu) idx = jc.nRsu - 1;
            rsuIdx = (uint32_t)idx;
        }
        Ipv4Address rA = ifc.GetAddress(nVeh + rsuIdx);
        OnOffHelper oo("ns3::UdpSocketFactory", InetSocketAddress(rA, p1));
        oo.SetAttribute("DataRate",   DataRateValue(DataRate("10kbps")));
        oo.SetAttribute("PacketSize", UintegerValue(500));
        oo.SetAttribute("OnTime",     StringValue("ns3::ConstantRandomVariable[Constant=1]"));
        oo.SetAttribute("OffTime",    StringValue("ns3::ConstantRandomVariable[Constant=0]"));
        oo.Install(vN.Get(i)).Start(Seconds(10.0 + i * 0.05));
    }

    // V2V pairs - reduced for corridor
    uint16_t p2 = 6000;
    uint32_t nP = std::max((uint32_t)4, nVeh / (jc.corridor ? 10 : 5));
    for (uint32_t i = 0; i < nP; i++) {
        uint32_t src = i % nVeh;
        uint32_t dst = (src + nVeh / 2 + i) % nVeh;
        if (dst == src) dst = (dst + 1) % nVeh;
        PacketSinkHelper vs("ns3::UdpSocketFactory",
                            InetSocketAddress(Ipv4Address::GetAny(), p2 + i));
        vs.Install(vN.Get(dst)).Start(Seconds(0.5));
        OnOffHelper v2("ns3::UdpSocketFactory",
                       InetSocketAddress(ifc.GetAddress(dst), p2 + i));
        v2.SetAttribute("DataRate",   DataRateValue(DataRate("5kbps")));
        v2.SetAttribute("PacketSize", UintegerValue(250));
        v2.SetAttribute("OnTime",     StringValue("ns3::ConstantRandomVariable[Constant=1]"));
        v2.SetAttribute("OffTime",    StringValue("ns3::ConstantRandomVariable[Constant=0]"));
        v2.Install(vN.Get(src)).Start(Seconds(15.0));
    }

    FlowMonitorHelper fH;
    Ptr<FlowMonitor> fm = fH.InstallAll();
    Simulator::Stop(Seconds(simTime));
    Simulator::Run();

    // ===== Physical energy model post-processing =====
    double packetDurationS = packetDurationUs * 1e-6;
    double totalTx = 0;
    for (uint32_t i = 0; i < nVeh; i++) totalTx += g_nodeTxAll[i];
    double avgRxPerNode = totalTx / nVeh * rxMultiplier;

    std::vector<double> energies, lifetimes, drainRates;
    std::vector<int> isDead;
    uint32_t deadCount = 0;
    std::mt19937 gen(seed * 31 + 17);
    std::normal_distribution<double> posVar(1.0, 0.08);  // Gaussian jitter, sd 8%, clipped to 0.7-1.3 below

    for (uint32_t i = 0; i < nVeh; i++) {
        double activeTime = (g_nodeTxAll[i] + avgRxPerNode) * packetDurationS;
        activeTime *= std::max(0.7, std::min(1.3, posVar(gen)));
        if (activeTime > simTime) activeTime = simTime;
        double idleTime = simTime - activeTime;
        double eActive = activeTime * activePower;
        double eIdle   = idleTime * idlePower;
        double eTotal  = eActive + eIdle;
        energies.push_back(eTotal);
        double drainRate = eTotal / simTime;
        drainRates.push_back(drainRate);
        double lifetime = batteryJ / drainRate;
        lifetimes.push_back(lifetime);
        bool dead = lifetime < simTime;
        isDead.push_back(dead ? 1 : 0);
        if (dead) deadCount++;
    }

    double aC = std::accumulate(energies.begin(), energies.end(), 0.0) / nVeh;
    double aR = batteryJ - aC; if (aR < 0) aR = 0;
    double mn = batteryJ - *std::max_element(energies.begin(), energies.end());
    double mx = batteryJ - *std::min_element(energies.begin(), energies.end());
    if (mn < 0) mn = 0;
    double va = 0; for (double e : energies) va += (e - aC) * (e - aC);
    double sd = std::sqrt(va / nVeh);
    double avgDrain = std::accumulate(drainRates.begin(), drainRates.end(), 0.0) / nVeh;
    double avgLifetime = std::accumulate(lifetimes.begin(), lifetimes.end(), 0.0) / nVeh;
    if (avgLifetime > simTime * 5) avgLifetime = simTime * 5;

    double tD=0; uint64_t tx=0,rx=0,rxBytes=0;
    auto cl = DynamicCast<Ipv4FlowClassifier>(fH.GetClassifier());
    for (auto& kv : fm->GetFlowStats()) {
        auto t = cl->FindFlow(kv.first);
        if (t.destinationPort >= 5000 && t.destinationPort <= 6100) {
            tx += kv.second.txPackets; rx += kv.second.rxPackets; rxBytes += kv.second.rxBytes;
            if (kv.second.rxPackets > 0) tD += kv.second.delaySum.GetMilliSeconds();
        }
    }
    double trafficDuration = simTime - 10.0; if (trafficDuration < 1) trafficDuration = simTime;
    double throughputKbps = (rxBytes * 8.0 / 1000.0) / trafficDuration;
    double pdr = tx ? (double)rx/tx*100 : 0;
    double dly = rx ? tD/rx : 0;

    NS_LOG_UNCOND("\n--- AODV ["<<junction<<"/"<<density<<"] ---");
    NS_LOG_UNCOND("  Battery="<<batteryJ<<"J | Avg consumed="<<aC<<"J");
    NS_LOG_UNCOND("  Drain rate: "<<avgDrain*1000<<" mW | Lifetime: "<<avgLifetime<<"s");
    NS_LOG_UNCOND("  Dead nodes: "<<deadCount<<"/"<<nVeh);
    NS_LOG_UNCOND("  PDR="<<pdr<<"% | Delay="<<dly<<"ms | Ctrl="<<g_totalCtrl);
    NS_LOG_UNCOND("  Avg per-node TX: "<<(totalTx/nVeh));

    std::string fn = outDir + "aodv_" + junction + "_" + density + ".csv";
    std::ofstream f(fn);
    f << "Metric,Value\nProtocol,AODV\nJunction," << junction << "\nDensity," << density
      << "\nNumVehicles," << nVeh << "\nNumRsu," << jc.nRsu
      << "\nSimulationTime," << simTime << std::fixed << std::setprecision(6)
      << "\nBatteryJ," << batteryJ
      << "\nAvgEnergyConsumed," << aC << "\nAvgResidualEnergy," << aR
      << "\nMinResidualEnergy," << mn << "\nMaxResidualEnergy," << mx
      << "\nEnergyStdDev," << sd << "\nDeadNodes," << deadCount
      << "\nNetworkLifetime," << avgLifetime << "\nAvgDrainRate," << avgDrain
      << "\nTotalTxPackets," << tx << "\nTotalRxPackets," << rx
      << std::setprecision(4)
      << "\nPacketDeliveryRatio," << pdr << "\nAvgEndToEndDelay," << dly
      << "\nControlOverhead," << g_totalCtrl << "\nAvgThroughput," << throughputKbps << "\n";
    f.close();

    std::string nf2 = outDir + "aodv_" + junction + "_" + density + "_nodes.csv";
    std::ofstream nf(nf2);
    nf << "NodeID,ResidualEnergy,EnergyConsumed,DrainRate,Lifetime,IsDead,TxCount\n";
    for (uint32_t i = 0; i < nVeh; i++) {
        double r = batteryJ - energies[i]; if (r < 0) r = 0;
        nf << i << "," << std::fixed << std::setprecision(4) << r << "," << energies[i]
           << "," << drainRates[i] << "," << lifetimes[i] << "," << isDead[i]
           << "," << g_nodeTxAll[i] << "\n";
    }
    nf.close();
    NS_LOG_UNCOND("  Saved: " << fn << "\n");
    Simulator::Destroy();
    return 0;
}
