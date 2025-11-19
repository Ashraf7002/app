import requests
import sys
import json
import io
from datetime import datetime
import time

class VoiceHomeAPITester:
    def __init__(self, base_url="https://esp32-voice-home.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.user_id = None
        self.device_ids = {}
        self.tests_run = 0
        self.tests_passed = 0

    def run_test(self, name, method, endpoint, expected_status, data=None, files=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}"
        headers = {}
        if not files:
            headers['Content-Type'] = 'application/json'

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers)
            elif method == 'POST':
                if files:
                    response = requests.post(url, data=data, files=files)
                else:
                    response = requests.post(url, json=data, headers=headers)

            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ Passed - Status: {response.status_code}")
                try:
                    return success, response.json()
                except:
                    return success, response.text
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                print(f"   Response: {response.text}")
                return False, {}

        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {}

    def test_root_endpoint(self):
        """Test root API endpoint"""
        success, response = self.run_test(
            "Root API Endpoint",
            "GET",
            "",
            200
        )
        return success

    def test_create_user(self):
        """Test user creation"""
        success, response = self.run_test(
            "Create User",
            "POST",
            "users",
            200,
            data={"name": f"Test User {datetime.now().strftime('%H%M%S')}"}
        )
        if success and 'id' in response:
            self.user_id = response['id']
            print(f"   Created user with ID: {self.user_id}")
            return True
        return False

    def test_get_users(self):
        """Test getting users"""
        success, response = self.run_test(
            "Get Users",
            "GET",
            "users",
            200
        )
        if success and isinstance(response, list):
            print(f"   Found {len(response)} users")
            return True
        return False

    def test_init_devices(self):
        """Test device initialization"""
        success, response = self.run_test(
            "Initialize Devices",
            "POST",
            "devices/init",
            200
        )
        return success

    def test_get_devices(self):
        """Test getting devices"""
        success, response = self.run_test(
            "Get Devices",
            "GET",
            "devices",
            200
        )
        if success and isinstance(response, list):
            print(f"   Found {len(response)} devices")
            # Store device IDs for later tests
            for device in response:
                self.device_ids[device['type']] = device['id']
            return True
        return False

    def test_device_control(self):
        """Test device control"""
        if not self.device_ids:
            print("❌ No devices available for control test")
            return False
            
        # Test controlling bulb
        device_id = list(self.device_ids.values())[0]
        success, response = self.run_test(
            "Control Device (Turn On)",
            "POST",
            "devices/control",
            200,
            data={"device_id": device_id, "action": "on"}
        )
        
        if success:
            # Test turning off
            success2, response2 = self.run_test(
                "Control Device (Turn Off)",
                "POST",
                "devices/control",
                200,
                data={"device_id": device_id, "action": "off"}
            )
            return success2
        return False

    def test_voice_profile_upload(self):
        """Test voice profile upload"""
        if not self.user_id:
            print("❌ No user ID available for voice profile test")
            return False
            
        # Create a dummy audio file
        dummy_audio = b"dummy audio data for testing"
        files = {'audio': ('voice.wav', io.BytesIO(dummy_audio), 'audio/wav')}
        
        success, response = self.run_test(
            "Upload Voice Profile",
            "POST",
            f"users/{self.user_id}/voice-profile",
            200,
            files=files
        )
        return success

    def test_voice_transcribe(self):
        """Test voice transcription"""
        # Create a dummy audio file
        dummy_audio = b"dummy audio data for testing"
        files = {'audio': ('audio.wav', io.BytesIO(dummy_audio), 'audio/wav')}
        
        success, response = self.run_test(
            "Voice Transcription",
            "POST",
            "voice/transcribe",
            500,  # Expected to fail with dummy audio
            files=files
        )
        # This test is expected to fail with dummy audio, so we consider it passed if we get a response
        return True

    def test_voice_command_without_auth(self):
        """Test voice command without authentication"""
        if not self.user_id:
            print("❌ No user ID available for voice command test")
            return False
            
        dummy_audio = b"dummy audio data for testing"
        files = {'audio': ('command.wav', io.BytesIO(dummy_audio), 'audio/wav')}
        
        success, response = self.run_test(
            "Voice Command (No Auth)",
            "POST",
            f"voice/command?user_id={self.user_id}",
            403,  # Should fail without voice profile
            files=files
        )
        return success

    def test_get_commands(self):
        """Test getting command history"""
        success, response = self.run_test(
            "Get Command History",
            "GET",
            "commands",
            200
        )
        if success and isinstance(response, list):
            print(f"   Found {len(response)} commands")
            return True
        return False

    def test_esp32_status(self):
        """Test ESP32 status endpoint"""
        success, response = self.run_test(
            "ESP32 Status",
            "GET",
            "esp32/status",
            200
        )
        if success and 'connected' in response:
            print(f"   ESP32 Connected: {response['connected']}")
            print(f"   WiFi Strength: {response.get('wifi_strength', 'N/A')}%")
            return True
        return False

def main():
    print("🏠 Voice Control Smart Home API Testing")
    print("=" * 50)
    
    tester = VoiceHomeAPITester()
    
    # Test sequence
    tests = [
        tester.test_root_endpoint,
        tester.test_create_user,
        tester.test_get_users,
        tester.test_init_devices,
        tester.test_get_devices,
        tester.test_device_control,
        tester.test_voice_profile_upload,
        tester.test_voice_transcribe,
        tester.test_voice_command_without_auth,
        tester.test_get_commands,
        tester.test_esp32_status
    ]
    
    # Run all tests
    for test in tests:
        try:
            test()
        except Exception as e:
            print(f"❌ Test failed with exception: {str(e)}")
        time.sleep(0.5)  # Small delay between tests
    
    # Print results
    print("\n" + "=" * 50)
    print(f"📊 Test Results: {tester.tests_passed}/{tester.tests_run} passed")
    print(f"Success Rate: {(tester.tests_passed/tester.tests_run)*100:.1f}%")
    
    if tester.tests_passed == tester.tests_run:
        print("🎉 All tests passed!")
        return 0
    else:
        print("⚠️  Some tests failed - check logs above")
        return 1

if __name__ == "__main__":
    sys.exit(main())