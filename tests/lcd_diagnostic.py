import serial
import time

port = "/dev/ttyAMA0"  # Try this first
ser = serial.Serial(port=port, baudrate=115200, timeout=1.0)
print(f"Port {port} opened successfully")

# Send handshake
handshake = bytes.fromhex("AA 00 CC 33 C3 3C")
print(f"Sending handshake: {handshake.hex().upper()}")
ser.write(handshake)
ser.flush()

time.sleep(1.0)  # Wait longer for response
response = ser.read(100)
print(f"Response: {response.hex(' ').upper() if response else 'NO DATA RECEIVED'}")
print(f"Response length: {len(response)} bytes")

ser.close()