import unittest
import socket
from unittest.mock import patch, MagicMock

# Simple Python implementation of WOL logic to test format and send behavior
def clean_mac(mac: str) -> bytes:
    clean = mac.replace(":", "").replace("-", "").strip()
    if len(clean) != 12:
        raise ValueError("Invalid MAC address length")
    return bytes.fromhex(clean)

def build_magic_packet(mac: str) -> bytes:
    mac_bytes = clean_mac(mac)
    return b"\xff" * 6 + mac_bytes * 16

def send_wol(mac: str, ip: str, port: int = 9):
    packet = build_magic_packet(mac)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.sendto(packet, (ip, port))
    sock.close()

class TestTier1Wol(unittest.TestCase):
    def test_wol_magic_packet_format(self):
        mac = "AA:BB:CC:DD:EE:FF"
        packet = build_magic_packet(mac)
        self.assertEqual(len(packet), 102)
        self.assertEqual(packet[:6], b"\xff" * 6)
        mac_bytes = bytes.fromhex("AABBCCDDEEFF")
        for i in range(16):
            start = 6 + i * 6
            self.assertEqual(packet[start:start+6], mac_bytes)

    @patch("socket.socket")
    def test_wol_udp_broadcast(self, mock_socket_class):
        mock_socket = MagicMock()
        mock_socket_class.return_value = mock_socket
        
        mac = "AA:BB:CC:DD:EE:FF"
        broadcast_ip = "192.168.1.255"
        send_wol(mac, broadcast_ip, port=9)
        
        mock_socket_class.assert_called_once_with(socket.AF_INET, socket.SOCK_DGRAM)
        mock_socket.setsockopt.assert_called_once_with(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        
        # Verify packet sent to broadcast IP and correct port
        called_args = mock_socket.sendto.call_args[0]
        sent_packet = called_args[0]
        dest_addr = called_args[1]
        
        self.assertEqual(dest_addr, (broadcast_ip, 9))
        self.assertEqual(len(sent_packet), 102)

    @patch("socket.socket")
    def test_wol_udp_port_7(self, mock_socket_class):
        mock_socket = MagicMock()
        mock_socket_class.return_value = mock_socket
        
        mac = "AA:BB:CC:DD:EE:FF"
        broadcast_ip = "192.168.1.255"
        send_wol(mac, broadcast_ip, port=7)
        
        called_args = mock_socket.sendto.call_args[0]
        dest_addr = called_args[1]
        self.assertEqual(dest_addr, (broadcast_ip, 7))

    def test_wol_mac_validation_colons(self):
        mac = "AA:BB:CC:DD:EE:FF"
        mac_bytes = clean_mac(mac)
        self.assertEqual(mac_bytes, bytes.fromhex("AABBCCDDEEFF"))

    def test_wol_mac_validation_dashes(self):
        mac = "AA-BB-CC-DD-EE-FF"
        mac_bytes = clean_mac(mac)
        self.assertEqual(mac_bytes, bytes.fromhex("AABBCCDDEEFF"))
