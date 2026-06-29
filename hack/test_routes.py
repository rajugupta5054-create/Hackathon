"""
Quick test to check if the Flask app routes are accessible
"""
import requests

BASE_URL = "http://localhost:5000"

print("=" * 50)
print("Testing TraceForge Application Routes")
print("=" * 50)

# Test 1: Root route
try:
    response = requests.get(f"{BASE_URL}/", timeout=5)
    print(f"\n✓ Root route (/): Status {response.status_code}")
    print(f"  Redirects to: {response.url}")
except Exception as e:
    print(f"\n✗ Root route failed: {e}")

# Test 2: Login page
try:
    response = requests.get(f"{BASE_URL}/login", timeout=5)
    print(f"\n✓ Login page (/login): Status {response.status_code}")
    if response.status_code == 200:
        print(f"  Page loaded successfully")
except Exception as e:
    print(f"\n✗ Login page failed: {e}")

# Test 3: Check if server is running
try:
    response = requests.get(BASE_URL, timeout=5)
    print(f"\n✓ Server is running at {BASE_URL}")
except requests.exceptions.ConnectionError:
    print(f"\n✗ Server is NOT running at {BASE_URL}")
    print("  → Start the server with: python app.py")
except Exception as e:
    print(f"\n✗ Connection error: {e}")

print("\n" + "=" * 50)
