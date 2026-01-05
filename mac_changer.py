#!/usr/bin/env python3
"""
MAC Address Changer for Parrot OS
Author: [Your Name]
Description: Tool to change MAC address temporarily and revert to original
"""

import subprocess
import argparse
import re
import time
import json
import os
from datetime import datetime

class MACChanger:
    def __init__(self, interface="ens33", log_file="mac_changes.log"):
        """
        Initialize MAC Changer
        
        Args:
            interface (str): Network interface name (default: ens33)
            log_file (str): File to log MAC changes
        """
        self.interface = interface
        self.log_file = log_file
        self.original_mac = None
        self.backup_file = f"mac_backup_{interface}.json"
        
    def run_command(self, command):
        """Execute shell command and return output"""
        try:
            result = subprocess.run(command, shell=True, capture_output=True, text=True)
            return result.returncode, result.stdout, result.stderr
        except Exception as e:
            return 1, "", str(e)
    
    def get_current_mac(self):
        """Get current MAC address of the interface"""
        # Try multiple methods to get MAC address
        methods = [
            f"ip link show {self.interface}",
            f"cat /sys/class/net/{self.interface}/address",
            f"ifconfig {self.interface}"
        ]
        
        for cmd in methods:
            returncode, output, error = self.run_command(cmd)
            if returncode == 0:
                # Extract MAC address using regex
                mac_pattern = r"([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}"
                match = re.search(mac_pattern, output)
                if match:
                    return match.group(0).lower()
        
        return None
    
    def validate_mac(self, mac_address):
        """Validate MAC address format"""
        mac_pattern = r"^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$"
        return re.match(mac_pattern, mac_address) is not None
    
    def save_original_mac(self):
        """Save original MAC address to backup file"""
        original_mac = self.get_current_mac()
        if original_mac:
            backup_data = {
                "interface": self.interface,
                "original_mac": original_mac,
                "timestamp": datetime.now().isoformat(),
                "system_info": self.get_system_info()
            }
            
            with open(self.backup_file, 'w') as f:
                json.dump(backup_data, f, indent=2)
            
            self.original_mac = original_mac
            print(f"[+] Original MAC ({original_mac}) saved to {self.backup_file}")
            return True
        return False
    
    def get_system_info(self):
        """Get system information"""
        info = {}
        commands = {
            "hostname": "hostname",
            "os": "cat /etc/os-release | grep PRETTY_NAME",
            "kernel": "uname -r"
        }
        
        for key, cmd in commands.items():
            returncode, output, _ = self.run_command(cmd)
            if returncode == 0:
                info[key] = output.strip().split('=')[-1].strip('"') if '=' in output else output.strip()
        
        return info
    
    def change_mac(self, new_mac):
        """
        Change MAC address of the interface
        
        Args:
            new_mac (str): New MAC address to set
        """
        # Validate MAC format
        if not self.validate_mac(new_mac):
            print(f"[-] Invalid MAC address format: {new_mac}")
            print("[+] Valid format: XX:XX:XX:XX:XX:XX (hexadecimal pairs)")
            return False
        
        print(f"[+] Current MAC: {self.get_current_mac()}")
        print(f"[+] Changing MAC to: {new_mac}")
        
        # Bring interface down
        print(f"[+] Bringing {self.interface} down...")
        returncode, _, error = self.run_command(f"sudo ip link set dev {self.interface} down")
        if returncode != 0:
            print(f"[-] Failed to bring interface down: {error}")
            return False
        
        # Change MAC address
        print(f"[+] Setting new MAC address...")
        returncode, _, error = self.run_command(f"sudo ip link set dev {self.interface} address {new_mac}")
        if returncode != 0:
            print(f"[-] Failed to set MAC address: {error}")
            # Try to bring interface back up
            self.run_command(f"sudo ip link set dev {self.interface} up")
            return False
        
        # Bring interface up
        print(f"[+] Bringing {self.interface} up...")
        returncode, _, error = self.run_command(f"sudo ip link set dev {self.interface} up")
        if returncode != 0:
            print(f"[-] Failed to bring interface up: {error}")
            return False
        
        # Verify change
        time.sleep(2)
        current_mac = self.get_current_mac()
        
        if current_mac == new_mac.lower():
            print(f"[+] MAC address successfully changed to: {current_mac}")
            
            # Log the change
            self.log_change(new_mac)
            return True
        else:
            print(f"[-] Failed to change MAC. Current: {current_mac}")
            return False
    
    def log_change(self, new_mac):
        """Log MAC change to file"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "interface": self.interface,
            "old_mac": self.original_mac,
            "new_mac": new_mac,
            "status": "changed"
        }
        
        # Read existing log or create new
        if os.path.exists(self.log_file):
            with open(self.log_file, 'r') as f:
                try:
                    log_data = json.load(f)
                except:
                    log_data = []
        else:
            log_data = []
        
        log_data.append(log_entry)
        
        with open(self.log_file, 'w') as f:
            json.dump(log_data, f, indent=2)
        
        print(f"[+] Change logged to {self.log_file}")
    
    def revert_to_original(self):
        """Revert to original MAC address"""
        # Load original MAC from backup
        if not os.path.exists(self.backup_file):
            print(f"[-] Backup file not found: {self.backup_file}")
            return False
        
        with open(self.backup_file, 'r') as f:
            backup_data = json.load(f)
        
        original_mac = backup_data.get("original_mac")
        if not original_mac:
            print("[-] Could not find original MAC in backup file")
            return False
        
        print(f"[+] Reverting to original MAC: {original_mac}")
        
        # Change back to original MAC
        if self.change_mac(original_mac):
            print("[+] Successfully reverted to original MAC")
            
            # Log reversion
            self.log_change(original_mac)
            return True
        
        return False
    
    def random_mac(self):
        """Generate a random MAC address"""
        import random
        
        # First byte should be even (unicast) and not multicast (bit 0 = 0)
        # Also avoid locally administered addresses if not needed
        first_byte = random.randint(0x00, 0xFE) & 0xFE  # Make sure it's even
        
        mac_parts = [f"{first_byte:02x}"]
        for _ in range(5):
            mac_parts.append(f"{random.randint(0x00, 0xff):02x}")
        
        random_mac = ":".join(mac_parts)
        print(f"[+] Generated random MAC: {random_mac}")
        return random_mac
    
    def list_interfaces(self):
        """List all available network interfaces"""
        returncode, output, _ = self.run_command("ip link show")
        if returncode == 0:
            print("\n[+] Available network interfaces:")
            print("=" * 40)
            print(output)
        else:
            print("[-] Could not list interfaces")
    
    def show_status(self):
        """Show current MAC and interface status"""
        current_mac = self.get_current_mac()
        print(f"\n[+] Interface: {self.interface}")
        print(f"[+] Current MAC: {current_mac if current_mac else 'Not found'}")
        
        if os.path.exists(self.backup_file):
            with open(self.backup_file, 'r') as f:
                backup = json.load(f)
            print(f"[+] Original MAC: {backup.get('original_mac', 'Not saved')}")
        else:
            print("[+] Original MAC: Not saved (use --save-first)")
        
        # Show IP address
        returncode, output, _ = self.run_command(f"ip addr show {self.interface}")
        if returncode == 0:
            ip_pattern = r"inet (\d+\.\d+\.\d+\.\d+)"
            match = re.search(ip_pattern, output)
            if match:
                print(f"[+] IP Address: {match.group(1)}")
        
        print("=" * 40)

def main():
    parser = argparse.ArgumentParser(
        description="MAC Address Changer for Parrot OS",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --change 00:11:22:33:44:55
  %(prof)s --random
  %(prog)s --revert
  %(prog)s --interface wlan0 --random
        """
    )
    
    parser.add_argument("-i", "--interface", default="ens33",
                       help="Network interface (default: ens33)")
    parser.add_argument("-c", "--change", metavar="MAC",
                       help="Change to specific MAC address")
    parser.add_argument("-r", "--random", action="store_true",
                       help="Change to random MAC address")
    parser.add_argument("-R", "--revert", action="store_true",
                       help="Revert to original MAC address")
    parser.add_argument("-s", "--save-first", action="store_true",
                       help="Save original MAC before changing")
    parser.add_argument("-l", "--list", action="store_true",
                       help="List all network interfaces")
    parser.add_argument("-S", "--status", action="store_true",
                       help="Show current MAC status")
    parser.add_argument("--show-log", action="store_true",
                       help="Show change log")
    
    args = parser.parse_args()
    
    # Create MAC changer instance
    changer = MACChanger(interface=args.interface)
    
    if args.list:
        changer.list_interfaces()
        return
    
    if args.status:
        changer.show_status()
        return
    
    if args.show_log:
        if os.path.exists(changer.log_file):
            with open(changer.log_file, 'r') as f:
                log_data = json.load(f)
            print(json.dumps(log_data, indent=2))
        else:
            print("No log file found")
        return
    
    # Check if running as root
    if os.geteuid() != 0:
        print("[!] Warning: This script requires sudo privileges")
        print("[+] Run with: sudo python3 mac_changer.py [options]")
    
    # Main operations
    if args.save_first:
        changer.save_original_mac()
    
    if args.revert:
        changer.revert_to_original()
    elif args.random:
        if args.save_first or not os.path.exists(changer.backup_file):
            changer.save_original_mac()
        random_mac = changer.random_mac()
        changer.change_mac(random_mac)
    elif args.change:
        if args.save_first or not os.path.exists(changer.backup_file):
            changer.save_original_mac()
        changer.change_mac(args.change)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()