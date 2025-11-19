import { useState, useEffect, useRef } from "react";
import "@/App.css";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";
import axios from "axios";
import { Mic, MicOff, Power, Fan, Thermometer, Lock, Wifi, Cpu, Loader2 } from "lucide-react";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

function App() {
  const [user, setUser] = useState(null);
  const [devices, setDevices] = useState([]);
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [esp32Status, setEsp32Status] = useState({ connected: false, wifi_strength: 0 });
  const [commandHistory, setCommandHistory] = useState([]);
  const [voiceSetup, setVoiceSetup] = useState(false);
  
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);

  useEffect(() => {
    initApp();
  }, []);

  const initApp = async () => {
    try {
      // Check if already initialized by checking users
      const usersCheck = await axios.get(`${API}/users`);
      
      if (usersCheck.data.length === 0) {
        // First time - initialize everything
        await axios.post(`${API}/devices/init`);
        await axios.post(`${API}/users`, { name: "Admin User" });
      }
      
      // Get current user
      const users = await axios.get(`${API}/users`);
      setUser(users.data[0]);
      
      // Load devices
      await loadDevices();
      
      // Load ESP32 status
      await loadESP32Status();
      
      // Load command history
      await loadCommands();
      
    } catch (error) {
      console.error("Init error:", error);
      toast.error("Failed to initialize app");
    }
  };

  const loadDevices = async () => {
    try {
      const res = await axios.get(`${API}/devices`);
      setDevices(res.data);
    } catch (error) {
      console.error("Load devices error:", error);
    }
  };

  const loadESP32Status = async () => {
    try {
      const res = await axios.get(`${API}/esp32/status`);
      setEsp32Status(res.data);
    } catch (error) {
      console.error("Load ESP32 status error:", error);
    }
  };

  const loadCommands = async () => {
    try {
      const res = await axios.get(`${API}/commands`);
      setCommandHistory(res.data.slice(0, 5));
    } catch (error) {
      console.error("Load commands error:", error);
    }
  };

  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;
      audioChunksRef.current = [];

      mediaRecorder.ondataavailable = (event) => {
        audioChunksRef.current.push(event.data);
      };

      mediaRecorder.onstop = async () => {
        const audioBlob = new Blob(audioChunksRef.current, { type: 'audio/wav' });
        
        if (voiceSetup) {
          await setupVoiceProfile(audioBlob);
        } else {
          await processVoiceCommand(audioBlob);
        }
        
        stream.getTracks().forEach(track => track.stop());
      };

      mediaRecorder.start();
      setIsRecording(true);
      toast.success(voiceSetup ? "Recording voice sample..." : "Listening...");
    } catch (error) {
      console.error("Recording error:", error);
      toast.error("Failed to access microphone");
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
    }
  };

  const setupVoiceProfile = async (audioBlob) => {
    try {
      setIsProcessing(true);
      const formData = new FormData();
      formData.append('audio', audioBlob, 'voice.wav');

      await axios.post(`${API}/users/${user.id}/voice-profile`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });

      setVoiceSetup(false);
      toast.success("Voice profile set up successfully!");
      
      // Reload user
      const users = await axios.get(`${API}/users`);
      setUser(users.data[0]);
    } catch (error) {
      console.error("Voice setup error:", error);
      toast.error("Failed to set up voice profile");
    } finally {
      setIsProcessing(false);
    }
  };

  const processVoiceCommand = async (audioBlob) => {
    if (!user?.is_authenticated) {
      toast.error("Please set up voice authentication first");
      return;
    }

    try {
      setIsProcessing(true);
      const formData = new FormData();
      formData.append('audio', audioBlob, 'command.wav');

      const res = await axios.post(`${API}/voice/command?user_id=${user.id}`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });

      if (res.data.success) {
        toast.success(`${res.data.device} turned ${res.data.action}`);
        await loadDevices();
        await loadCommands();
      } else {
        toast.error(res.data.message || "Command not understood");
      }
    } catch (error) {
      console.error("Command error:", error);
      toast.error(error.response?.data?.detail || "Failed to process command");
    } finally {
      setIsProcessing(false);
    }
  };

  const toggleDevice = async (deviceId, currentStatus) => {
    try {
      await axios.post(`${API}/devices/control`, {
        device_id: deviceId,
        action: currentStatus ? "off" : "on"
      });
      
      await loadDevices();
      toast.success("Device updated");
    } catch (error) {
      console.error("Toggle error:", error);
      toast.error("Failed to control device");
    }
  };

  const getDeviceIcon = (type) => {
    switch(type) {
      case 'bulb': return <Power className="w-6 h-6" />;
      case 'fan': return <Fan className="w-6 h-6" />;
      case 'ac': return <Thermometer className="w-6 h-6" />;
      case 'door': return <Lock className="w-6 h-6" />;
      default: return <Power className="w-6 h-6" />;
    }
  };

  return (
    <div className="App min-h-screen bg-gradient-to-br from-blue-50 via-white to-teal-50">
      <div className="container mx-auto px-4 py-8">
        {/* Header */}
        <div className="text-center mb-12">
          <h1 className="text-5xl font-bold bg-gradient-to-r from-blue-600 to-teal-600 bg-clip-text text-transparent mb-4" style={{fontFamily: 'Space Grotesk, sans-serif'}}>
            Voice Control Smart Home
          </h1>
          <p className="text-gray-600 text-lg" style={{fontFamily: 'Inter, sans-serif'}}>
            Control your home with your voice - Secure & Personalized
          </p>
        </div>

        {/* ESP32 Status */}
        <Card className="mb-8 border-2 border-blue-200 shadow-lg" data-testid="esp32-status-card">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Cpu className="w-5 h-5 text-blue-600" />
              ESP32 Controller Status
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-4">
                <div className={`w-4 h-4 rounded-full ${esp32Status.connected ? 'bg-green-500 animate-pulse' : 'bg-red-500'}`} />
                <span className="font-medium">{esp32Status.connected ? 'Connected' : 'Disconnected'}</span>
              </div>
              <div className="flex items-center gap-2">
                <Wifi className="w-5 h-5 text-blue-600" />
                <span className="text-sm text-gray-600">Signal: {esp32Status.wifi_strength}%</span>
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="grid md:grid-cols-2 gap-8 mb-8">
          {/* Voice Control */}
          <Card className="border-2 border-teal-200 shadow-lg" data-testid="voice-control-card">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Mic className="w-5 h-5 text-teal-600" />
                Voice Control Center
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              {!user?.is_authenticated && (
                <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-4">
                  <p className="text-sm text-yellow-800 mb-3">Set up voice authentication to start controlling devices</p>
                  <Button 
                    onClick={() => setVoiceSetup(true)} 
                    className="w-full bg-yellow-600 hover:bg-yellow-700"
                    data-testid="setup-voice-btn"
                  >
                    Setup Voice Profile
                  </Button>
                </div>
              )}

              {voiceSetup && (
                <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                  <p className="text-sm text-blue-800 mb-3">Press and hold to record a 3-5 second voice sample</p>
                  <Button 
                    onClick={() => setVoiceSetup(false)} 
                    variant="outline"
                    className="w-full"
                    data-testid="cancel-setup-btn"
                  >
                    Cancel Setup
                  </Button>
                </div>
              )}

              <div className="flex justify-center">
                <button
                  onMouseDown={startRecording}
                  onMouseUp={stopRecording}
                  onTouchStart={startRecording}
                  onTouchEnd={stopRecording}
                  disabled={isProcessing}
                  className={`w-32 h-32 rounded-full flex items-center justify-center transition-all duration-300 transform hover:scale-110 ${
                    isRecording 
                      ? 'bg-red-500 shadow-[0_0_40px_rgba(239,68,68,0.6)] animate-pulse' 
                      : 'bg-gradient-to-br from-blue-500 to-teal-500 shadow-lg hover:shadow-xl'
                  } ${isProcessing ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}`}
                  data-testid="voice-record-btn"
                >
                  {isProcessing ? (
                    <Loader2 className="w-12 h-12 text-white animate-spin" />
                  ) : isRecording ? (
                    <MicOff className="w-12 h-12 text-white" />
                  ) : (
                    <Mic className="w-12 h-12 text-white" />
                  )}
                </button>
              </div>
              
              <p className="text-center text-sm text-gray-600">
                {isProcessing ? 'Processing...' : isRecording ? 'Recording... Release to stop' : 'Press & hold to speak'}
              </p>

              {user?.is_authenticated && (
                <div className="bg-green-50 border border-green-200 rounded-lg p-3">
                  <p className="text-sm text-green-800 text-center">✓ Voice authenticated as {user.name}</p>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Command History */}
          <Card className="border-2 border-purple-200 shadow-lg" data-testid="command-history-card">
            <CardHeader>
              <CardTitle>Recent Commands</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {commandHistory.length === 0 ? (
                  <p className="text-gray-500 text-center py-8">No commands yet</p>
                ) : (
                  commandHistory.map((cmd, idx) => (
                    <div 
                      key={idx} 
                      className={`p-3 rounded-lg border ${
                        cmd.success 
                          ? 'bg-green-50 border-green-200' 
                          : 'bg-red-50 border-red-200'
                      }`}
                      data-testid={`command-item-${idx}`}
                    >
                      <p className="font-medium text-sm">{cmd.command_text}</p>
                      <p className="text-xs text-gray-600 mt-1">
                        {cmd.success ? `✓ ${cmd.action}` : '✗ Failed'}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Devices Grid */}
        <div className="mb-8">
          <h2 className="text-2xl font-bold mb-6" style={{fontFamily: 'Space Grotesk, sans-serif'}}>Your Devices</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            {devices.map((device) => (
              <Card 
                key={device.id} 
                className={`border-2 shadow-lg transition-all duration-300 hover:scale-105 ${
                  device.status 
                    ? 'border-green-400 bg-gradient-to-br from-green-50 to-white' 
                    : 'border-gray-300 bg-white'
                }`}
                data-testid={`device-card-${device.type}`}
              >
                <CardContent className="p-6">
                  <div className="flex justify-between items-start mb-4">
                    <div className={`p-3 rounded-lg ${
                      device.status 
                        ? 'bg-green-500 text-white' 
                        : 'bg-gray-200 text-gray-600'
                    }`}>
                      {getDeviceIcon(device.type)}
                    </div>
                    <Switch 
                      checked={device.status}
                      onCheckedChange={() => toggleDevice(device.id, device.status)}
                      data-testid={`device-switch-${device.type}`}
                    />
                  </div>
                  <h3 className="font-semibold text-lg mb-1">{device.name}</h3>
                  <p className={`text-sm font-medium ${
                    device.status ? 'text-green-600' : 'text-gray-500'
                  }`}>
                    {device.status ? 'ON' : 'OFF'}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>

        {/* ESP32 Code Section */}
        <Card className="border-2 border-indigo-200 shadow-lg" data-testid="esp32-code-card">
          <CardHeader>
            <CardTitle>ESP32 Arduino Code</CardTitle>
            <p className="text-sm text-gray-600">Upload this code to your ESP32 to connect with the system</p>
          </CardHeader>
          <CardContent>
            <pre className="bg-gray-900 text-green-400 p-4 rounded-lg overflow-x-auto text-sm">
{`#include <WiFi.h>
#include <HTTPClient.h>

const char* ssid = "YOUR_WIFI_SSID";
const char* password = "YOUR_WIFI_PASSWORD";
const char* serverUrl = "${BACKEND_URL}/api/esp32/status";

// GPIO Pins
const int BULB_PIN = 2;
const int FAN_PIN = 4;
const int AC_PIN = 5;
const int DOOR_PIN = 18;

void setup() {
  Serial.begin(115200);
  
  // Initialize pins
  pinMode(BULB_PIN, OUTPUT);
  pinMode(FAN_PIN, OUTPUT);
  pinMode(AC_PIN, OUTPUT);
  pinMode(DOOR_PIN, OUTPUT);
  
  // Connect to WiFi
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(1000);
    Serial.println("Connecting to WiFi...");
  }
  Serial.println("Connected to WiFi");
}

void loop() {
  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(serverUrl);
    int httpCode = http.GET();
    
    if (httpCode > 0) {
      String payload = http.getString();
      // Parse JSON and control devices
      // Example: Check device status and update GPIO
      Serial.println(payload);
    }
    
    http.end();
  }
  
  delay(2000); // Check every 2 seconds
}`}
            </pre>
            <div className="mt-4 flex gap-2" style={{position: 'relative', zIndex: 9999}}>
              <Button 
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  const codeElement = document.querySelector('[data-testid="esp32-code-card"] pre');
                  if (codeElement) {
                    navigator.clipboard.writeText(codeElement.textContent);
                    toast.success('Code copied to clipboard!');
                  }
                }}
                variant="outline"
                data-testid="copy-code-btn"
                style={{position: 'relative', zIndex: 10000}}
              >
                Copy Code
              </Button>
              <Button
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  const codeElement = document.querySelector('[data-testid="esp32-code-card"] pre');
                  if (codeElement) {
                    const element = document.createElement('a');
                    const file = new Blob([codeElement.textContent], {type: 'text/plain'});
                    element.href = URL.createObjectURL(file);
                    element.download = 'esp32_smart_home.ino';
                    document.body.appendChild(element);
                    element.click();
                    document.body.removeChild(element);
                    toast.success('Code downloaded!');
                  }
                }}
                variant="outline"
                data-testid="download-code-btn"
                style={{position: 'relative', zIndex: 10000}}
              >
                Download .ino File
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export default App;
