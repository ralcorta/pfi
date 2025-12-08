#!/usr/bin/env python3
"""
Script para enviar tráfico PCAP al sensor local
Lee un archivo PCAP, encapsula los paquetes en VXLAN y los envía al sensor local
"""

import os
import sys
import socket
import argparse
import time
from pathlib import Path

try:
    from scapy.all import rdpcap, Ether, IP, UDP, VXLAN, Raw
    from scapy.layers.inet import IP as IP_LAYER
except ImportError:
    print("Error: scapy no está instalado. Instálalo con: pip install scapy")
    sys.exit(1)


def get_script_dir():
    """Obtiene el directorio del script para usar rutas relativas"""
    return Path(__file__).parent.absolute()


def send_vxlan_packet(sock: socket.socket, inner_packet: bytes, vni: int, 
                     sensor_host: str, sensor_port: int):
    """
    Encapsula un paquete Ethernet en VXLAN y lo envía al sensor
    
    Args:
        sock: Socket UDP para enviar
        inner_packet: Paquete Ethernet interno (bytes)
        vni: Virtual Network Identifier
        sensor_host: Host del sensor
        sensor_port: Puerto del sensor (4789)
    """
    try:
        # Crear paquete VXLAN
        # VXLAN encapsula el paquete Ethernet interno
        vxlan_packet = VXLAN(vni=vni) / Raw(load=inner_packet)
        
        # Convertir a bytes
        vxlan_bytes = bytes(vxlan_packet)
        
        # Enviar al sensor
        sock.sendto(vxlan_bytes, (sensor_host, sensor_port))
        return True
    except Exception as e:
        print(f"Error enviando paquete VXLAN: {e}")
        return False


def extract_ethernet_packet(packet):
    """
    Extrae el paquete Ethernet de un paquete capturado
    
    Args:
        packet: Paquete de scapy
        
    Returns:
        bytes del paquete Ethernet o None si no se puede extraer
    """
    try:
        # Si el paquete ya es Ethernet, devolverlo
        if Ether in packet:
            return bytes(packet)
        
        # Si tiene capas IP, intentar construir un paquete Ethernet
        if IP_LAYER in packet:
            # Crear un paquete Ethernet con el IP como payload
            eth_packet = Ether() / packet
            return bytes(eth_packet)
        
        # Si es Raw, intentar parsearlo como Ethernet
        if Raw in packet:
            raw_data = packet[Raw].load
            try:
                eth_packet = Ether(raw_data)
                return bytes(eth_packet)
            except:
                # Si no se puede parsear como Ethernet, crear uno con Raw como payload
                eth_packet = Ether() / Raw(load=raw_data)
                return bytes(eth_packet)
        
        # Último recurso: encapsular todo en Ethernet
        eth_packet = Ether() / packet
        return bytes(eth_packet)
        
    except Exception as e:
        print(f"Error extrayendo paquete Ethernet: {e}")
        return None


def send_pcap_to_sensor(pcap_file: str, sensor_host: str = "localhost", 
                       sensor_port: int = 4789, vni: int = 3001, 
                       delay: float = 0.0, loop: int = 1):
    """
    Lee un archivo PCAP y envía los paquetes al sensor local encapsulados en VXLAN
    
    Args:
        pcap_file: Ruta al archivo PCAP
        sensor_host: Host del sensor (default: localhost)
        sensor_port: Puerto del sensor (default: 4789)
        vni: Virtual Network Identifier (default: 3001)
        delay: Delay entre paquetes en segundos (default: 0.0)
        loop: Número de veces a repetir el PCAP (default: 1)
    """
    # Resolver ruta relativa al directorio del script
    script_dir = get_script_dir()
    if not os.path.isabs(pcap_file):
        # Intentar ruta relativa al script primero
        pcap_path = script_dir / pcap_file
        if not pcap_path.exists():
            # Intentar ruta absoluta proporcionada
            pcap_path = Path(pcap_file)
    else:
        pcap_path = Path(pcap_file)
    
    if not pcap_path.exists():
        print(f"Error: Archivo PCAP no encontrado: {pcap_path}")
        return False
    
    print(f"📂 Leyendo archivo PCAP: {pcap_path}")
    
    try:
        packets = rdpcap(str(pcap_path))
        print(f"✅ Archivo PCAP cargado: {len(packets)} paquetes encontrados")
    except Exception as e:
        print(f"Error leyendo archivo PCAP: {e}")
        return False
    
    if len(packets) == 0:
        print("⚠️  El archivo PCAP está vacío")
        return False
    
    # Crear socket UDP
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        print(f"✅ Socket UDP creado")
    except Exception as e:
        print(f"Error creando socket: {e}")
        return False
    
    print(f"🚀 Enviando paquetes al sensor:")
    print(f"   Host: {sensor_host}")
    print(f"   Puerto: {sensor_port}")
    print(f"   VNI: {vni}")
    print(f"   Delay entre paquetes: {delay}s")
    print(f"   Repeticiones: {loop}")
    print()
    
    total_sent = 0
    total_failed = 0
    
    for loop_iteration in range(loop):
        if loop > 1:
            print(f"🔄 Iteración {loop_iteration + 1}/{loop}")
        
        for i, packet in enumerate(packets):
            # Extraer paquete Ethernet
            eth_packet_bytes = extract_ethernet_packet(packet)
            
            if eth_packet_bytes is None:
                total_failed += 1
                continue
            
            # Enviar paquete VXLAN
            if send_vxlan_packet(sock, eth_packet_bytes, vni, sensor_host, sensor_port):
                total_sent += 1
                if (i + 1) % 100 == 0:
                    print(f"   📤 Enviados {i + 1}/{len(packets)} paquetes...")
            else:
                total_failed += 1
            
            # Delay entre paquetes
            if delay > 0:
                time.sleep(delay)
        
        if loop > 1 and loop_iteration < loop - 1:
            print(f"   ⏸️  Pausa antes de la siguiente iteración...")
            time.sleep(1)
    
    sock.close()
    
    print()
    print("=" * 60)
    print(f"✅ Proceso completado")
    print(f"   📤 Paquetes enviados: {total_sent}")
    if total_failed > 0:
        print(f"   ❌ Paquetes fallidos: {total_failed}")
    print("=" * 60)
    
    return total_sent > 0


def main():
    parser = argparse.ArgumentParser(
        description="Envía tráfico PCAP al sensor local encapsulado en VXLAN",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  # Enviar PCAP con valores por defecto
  python scripts/send_pcap_to_local_sensor.py models/data/small/Malware/Zeus.pcap
  
  # Especificar host y puerto del sensor
  python scripts/send_pcap_to_local_sensor.py Zeus.pcap --host sensor-app --port 4789
  
  # Usar un VNI específico
  python scripts/send_pcap_to_local_sensor.py Zeus.pcap --vni 3001
  
  # Enviar con delay entre paquetes
  python scripts/send_pcap_to_local_sensor.py Zeus.pcap --delay 0.01
  
  # Repetir el PCAP 3 veces
  python scripts/send_pcap_to_local_sensor.py Zeus.pcap --loop 3
        """
    )
    
    parser.add_argument(
        "pcap_file",
        help="Ruta al archivo PCAP a enviar"
    )
    
    parser.add_argument(
        "--host",
        default="localhost",
        help="Host del sensor (default: localhost). Para Docker usa 'sensor-app'"
    )
    
    parser.add_argument(
        "--port",
        type=int,
        default=4789,
        help="Puerto del sensor (default: 4789)"
    )
    
    parser.add_argument(
        "--vni",
        type=int,
        default=3001,
        help="Virtual Network Identifier (default: 3001)"
    )
    
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Delay en segundos entre paquetes (default: 0.0)"
    )
    
    parser.add_argument(
        "--loop",
        type=int,
        default=1,
        help="Número de veces a repetir el PCAP (default: 1)"
    )
    
    args = parser.parse_args()
    
    # Validar VNI
    if args.vni < 1 or args.vni > 16777215:
        print(f"Error: VNI debe estar entre 1 y 16777215 (recibido: {args.vni})")
        sys.exit(1)
    
    # Validar delay
    if args.delay < 0:
        print(f"Error: Delay no puede ser negativo (recibido: {args.delay})")
        sys.exit(1)
    
    # Validar loop
    if args.loop < 1:
        print(f"Error: Loop debe ser al menos 1 (recibido: {args.loop})")
        sys.exit(1)
    
    success = send_pcap_to_sensor(
        pcap_file=args.pcap_file,
        sensor_host=args.host,
        sensor_port=args.port,
        vni=args.vni,
        delay=args.delay,
        loop=args.loop
    )
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()