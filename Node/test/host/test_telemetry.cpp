#include "telemetry_core.h"
#include <cassert>
#include <iostream>
#include <string>
int main(int argc, char** argv) {
    using namespace Telemetry;
    Snapshot s;
    const double values[] = {26.4,61.5,1008.2,25.1,60,2,150,500,3.3,-25,-82.5};
    std::memcpy(s.values, values, sizeof(values));
    for (unsigned i=0;i<4;++i) s.present[i]=s.available[i]=true;
    s.environmentAt=s.powerAt=100; s.ensStatus=0;
    std::string scenario=argc>1?argv[1]:"core";
    uint32_t now=200; bool sync=true; const char* device="node_01";
    if(scenario=="partial") {s.available[0]=false; s.present[3]=false;}
    if(scenario=="status") {s.ensStatus=2; s.powerOutOfRange=true;}
    if(scenario=="range") {s.values[0]=NAN; s.values[1]=101; s.values[2]=1101; s.values[5]=2.5; s.values[8]=16; s.values[9]=-400;}
    if(scenario=="unsynced") sync=false;
    if(scenario=="stale") now=6201;
    if(scenario=="zero_age") s.environmentAt=s.powerAt=0;
    if(scenario=="boundary") now=2100;
    if(scenario=="rollover") {s.environmentAt=s.powerAt=UINT32_MAX-100; now=99;}
    if(scenario=="node02") device="node_02";
    if(scenario=="unknown") device="node_03";
    uint8_t random[16]={}; char uuid[37]; uuid4(random,uuid);
    assert(std::strcmp(uuid,"00000000-0000-4000-8000-000000000000")==0);
    Packet p;
    bool built=build(s,device,uuid,1767225601123ULL,sync,now,p,scenario=="small_buffer"?50:sizeof(p.bytes));
    bool expected=scenario!="unsynced"&&scenario!="stale"&&scenario!="zero_age"&&scenario!="unknown"&&scenario!="small_buffer";
    assert(built==expected);
    if(built) {assert(p.length<=2048); std::cout<<p.bytes<<'\n';}
    Queue queue; Packet retry;
    if(built) {
        assert(queue.push(p)); assert(queue.push(p)); assert(!queue.push(p));
        assert(queue.peek(retry)); assert(retry.length==p.length);
        assert(std::memcmp(retry.bytes,p.bytes,p.length)==0);
        queue.pop(); queue.pop(); assert(!queue.peek(retry));
    }
    Backoff b; assert(b.due(0)); b.failed(UINT32_MAX-500); assert(!b.due(0)); assert(b.due(499));
    b.success(); assert(b.due(0));
    for (int i=0;i<10;++i) {b.failed(100); assert(!b.due(100)); assert(b.due(16100));}
    char stamp[25]; assert(!utc(0,stamp)); assert(utc(1767225601123ULL,stamp));
    assert(std::strcmp(stamp,"2026-01-01T00:00:01.123Z")==0);
}
