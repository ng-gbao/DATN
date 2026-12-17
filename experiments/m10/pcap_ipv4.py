"""Extract only matching IPv4/TCP header metrics from an Ethernet PCAP."""
from collections import defaultdict
import csv
import ipaddress
import struct
import sys


def main(path, pi, server, port):
    writer = csv.writer(sys.stdout)
    writer.writerow(("epoch_ns","direction","ip_bytes","ip_header_bytes","tcp_header_bytes",
                     "tcp_payload_bytes","duplicate_seq_bytes","flags"))
    ranges = defaultdict(list)
    with open(path,"rb") as file:
        magic=file.read(4)
        end, scale={b"\xd4\xc3\xb2\xa1":("<",1000),b"\xa1\xb2\xc3\xd4":(">",1000),
                   b"\x4d\x3c\xb2\xa1":("<",1),b"\xa1\xb2\x3c\x4d":(">",1)}[magic]
        header=file.read(20)
        if struct.unpack(end+"I",header[-4:])[0]!=1:
            raise ValueError("Ethernet PCAP required")
        while record:=file.read(16):
            sec,fraction,captured,_=struct.unpack(end+"IIII",record)
            frame=file.read(captured)
            if frame[12:14]!=b"\x08\x00":
                raise ValueError("unexpected link protocol")
            ihl=(frame[14]&15)*4
            ip_bytes=int.from_bytes(frame[16:18],"big")
            src,dst=(str(ipaddress.IPv4Address(frame[i:i+4])) for i in (26,30))
            tcp=frame[14+ihl:]
            source_port,destination_port,seq=struct.unpack("!HHI",tcp[:8])
            if (src,dst,destination_port)==(pi,server,port):
                direction,client_port="up",source_port
            elif (src,dst,source_port)==(server,pi,port):
                direction,client_port="down",destination_port
            else:
                raise ValueError("non-experimental packet")
            tcp_header=(tcp[12]>>4)*4
            flags=tcp[13]
            length=ip_bytes-ihl-tcp_header
            if length<0:
                raise ValueError("invalid IP length")
            key=(direction,client_port)
            if flags&2 and not flags&16:
                ranges.pop(("up",client_port),None)
                ranges.pop(("down",client_port),None)
            low=seq+bool(flags&2)
            high=low+length
            prior=ranges[key]
            # Per-window accounting assumes no 32-bit sequence wrap.
            duplicate=sum(max(0,min(high,b)-max(low,a)) for a,b in prior)
            if length:
                merged=[]
                for a,b in sorted([*prior,(low,high)]):
                    if merged and a<=merged[-1][1]:
                        merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
                    else:
                        merged.append((a,b))
                ranges[key]=merged
            writer.writerow((sec*10**9+fraction*scale,direction,ip_bytes,ihl,tcp_header,length,duplicate,flags))


if __name__=="__main__":
    main(sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]))
