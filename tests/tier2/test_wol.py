import unittest
import socket
from unittest.mock import patch, MagicMock

def validate_and_send_wol(mac: str, ip: str, socket_send_func=None, retry_count=3, network_available=True):
    if not network_available:
        raise OSError("Network disconnected")
        
    clean = mac.replace(":", "").replace("-", "").strip()
    if not clean:
        raise ValueError("Empty MAC address")
    if len(clean) != 12 or not all(c in "0123456789ABCDEFabcdef" for c in clean):
        raise ValueError("Malformed MAC address")
    
    try:
        # Validate IP format
        socket.inet_aton(ip)
    except OSError:
        raise ValueError("Invalid broadcast IP format")
        
    last_err = None
    for attempt in range(retry_count):
        try:
            if socket_send_func:
                socket_send_func()
            return True
        except socket.error as e:
            last_err = e
    if last_err:
        raise last_err
    return True

class TestTier2Wol(unittest.TestCase):
    def test_wol_empty_mac(self):
        with self.assertRaises(ValueError) as ctx:
            validate_and_send_wol("", "255.255.255.255")
        self.assertIn("Empty MAC address", str(ctx.exception))

    def test_wol_mac_malformed_chars(self):
        with self.assertRaises(ValueError) as ctx:
            validate_and_send_wol("AA:BB:CC:DD:EE:GG", "255.255.255.255") # 'G' is malformed
        self.assertIn("Malformed MAC address", str(ctx.exception))

    def test_wol_broadcast_ip_out_of_range(self):
        with self.assertRaises(ValueError) as ctx:
            validate_and_send_wol("AA:BB:CC:DD:EE:FF", "256.0.0.1")
        self.assertIn("Invalid broadcast IP", str(ctx.exception))

    def test_wol_network_disconnected(self):
        with self.assertRaises(OSError) as ctx:
            validate_and_send_wol("AA:BB:CC:DD:EE:FF", "255.255.255.255", network_available=False)
        self.assertIn("Network disconnected", str(ctx.exception))

    def test_wol_packet_send_retry(self):
        mock_send = MagicMock()
        # Raise socket error once, then succeed
        mock_send.side_effect = [socket.error("Socket busy"), True]
        
        # Should succeed because of retries
        success = validate_and_send_wol("AA:BB:CC:DD:EE:FF", "255.255.255.255", socket_send_func=mock_send)
        self.assertTrue(success)
        self.assertEqual(mock_send.call_count, 2)
