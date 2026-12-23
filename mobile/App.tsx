import { useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Image,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { Audio } from 'expo-av';
import * as ImagePicker from 'expo-image-picker';
import { StatusBar } from 'expo-status-bar';

const API_BASE = (process.env.EXPO_PUBLIC_API_URL || 'http://10.0.2.2:8080').replace(/\/$/, '');

export default function App() {
  const [photoUri, setPhotoUri] = useState<string | null>(null);
  const [recording, setRecording] = useState<Audio.Recording | null>(null);
  const [audioUri, setAudioUri] = useState<string | null>(null);
  const [caption, setCaption] = useState('');
  const [uploading, setUploading] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const pickFromGallery = async () => {
    const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) {
      Alert.alert('Permission needed', 'Allow photo library access to pick family photos.');
      return;
    }
    const res = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ['images'],
      quality: 0.9,
    });
    if (!res.canceled && res.assets[0]) {
      setPhotoUri(res.assets[0].uri);
      setStatusMessage(null);
    }
  };

  const captureFromCamera = async () => {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) {
      Alert.alert('Permission needed', 'Allow camera access to scan family photographs.');
      return;
    }
    const res = await ImagePicker.launchCameraAsync({
      quality: 0.9,
    });
    if (!res.canceled && res.assets[0]) {
      setPhotoUri(res.assets[0].uri);
      setStatusMessage(null);
    }
  };

  const toggleRecording = async () => {
    if (recording) {
      await recording.stopAndUnloadAsync();
      const uri = recording.getURI();
      setAudioUri(uri);
      setRecording(null);
      return;
    }

    const perm = await Audio.requestPermissionsAsync();
    if (!perm.granted) {
      Alert.alert('Permission needed', 'Allow microphone access to record voice notes.');
      return;
    }
    await Audio.setAudioModeAsync({
      allowsRecordingIOS: true,
      playsInSilentModeIOS: true,
    });
    const { recording: nextRec } = await Audio.Recording.createAsync(
      Audio.RecordingOptionsPresets.HIGH_QUALITY
    );
    setAudioUri(null);
    setRecording(nextRec);
  };

  const handleUpload = async () => {
    if (!photoUri) {
      Alert.alert('Photo required', 'Please capture or pick a family photo first.');
      return;
    }
    setUploading(true);
    setStatusMessage(null);

    try {
      const form = new FormData();
      form.append('photo', {
        uri: photoUri,
        name: 'memory.jpg',
        type: 'image/jpeg',
      } as unknown as Blob);

      if (audioUri) {
        form.append('audio', {
          uri: audioUri,
          name: 'voice_note.m4a',
          type: 'audio/m4a',
        } as unknown as Blob);
      }

      if (caption.trim()) {
        form.append('caption', caption.trim());
      }

      const resp = await fetch(`${API_BASE}/api/memories/upload`, {
        method: 'POST',
        body: form,
      });

      if (!resp.ok) {
        const text = await resp.text();
        throw new Error(text || `Upload failed (HTTP ${resp.status})`);
      }

      const data = await resp.json();
      setStatusMessage(
        `Saved Memory #${data.memory.id} (${data.memory.occasion}) in ${Math.round(
          data.pipeline.latency_ms
        )} ms.`
      );
      setPhotoUri(null);
      setAudioUri(null);
      setCaption('');
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Unable to upload memory.';
      Alert.alert('Upload failed', message);
    } finally {
      setUploading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <StatusBar style="dark" />
      <ScrollView contentContainerStyle={styles.container}>
        <Text style={styles.eyebrow}>YAADEIN 1.0</Text>
        <Text style={styles.title}>Quick Memory Capture</Text>
        <Text style={styles.subtitle}>
          Snap a fading print, record a voice note, and preserve it in your family timeline.
        </Text>

        {/* Photo Preview */}
        <View style={styles.card}>
          {photoUri ? (
            <Image source={{ uri: photoUri }} style={styles.preview} />
          ) : (
            <View style={styles.placeholder}>
              <Text style={styles.placeholderText}>No photograph selected yet</Text>
            </View>
          )}
          <View style={styles.row}>
            <TouchableOpacity style={styles.secondaryBtn} onPress={captureFromCamera}>
              <Text style={styles.secondaryBtnText}>Camera</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.secondaryBtn} onPress={pickFromGallery}>
              <Text style={styles.secondaryBtnText}>Gallery</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Voice Note Recorder */}
        <View style={styles.card}>
          <Text style={styles.label}>Voice Note (Optional)</Text>
          <TouchableOpacity
            style={[styles.recordBtn, recording && styles.recordBtnActive]}
            onPress={toggleRecording}
          >
            <Text style={styles.recordBtnText}>
              {recording ? 'Stop Recording' : audioUri ? 'Re-record Voice Note' : 'Record Voice Note'}
            </Text>
          </TouchableOpacity>
          {audioUri && <Text style={styles.helperText}>Voice note attached and ready.</Text>}
        </View>

        {/* Caption Input */}
        <View style={styles.card}>
          <Text style={styles.label}>Caption / Context (Optional)</Text>
          <TextInput
            style={styles.input}
            multiline
            numberOfLines={3}
            placeholder="e.g., Diwali evening in Jaipur, 1998 with Dadi..."
            placeholderTextColor="#857C6F"
            value={caption}
            onChangeText={setCaption}
          />
        </View>

        {/* Submit */}
        <TouchableOpacity
          style={[styles.submitBtn, (!photoUri || uploading) && styles.disabled]}
          disabled={!photoUri || uploading}
          onPress={handleUpload}
        >
          {uploading ? (
            <ActivityIndicator color="#FDFCFA" />
          ) : (
            <Text style={styles.submitBtnText}>Restore &amp; Save Memory</Text>
          )}
        </TouchableOpacity>

        {statusMessage && (
          <View style={styles.successBanner}>
            <Text style={styles.successText}>{statusMessage}</Text>
          </View>
        )}

        <Text style={styles.endpointHint}>API: {API_BASE}/api/memories/upload</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: '#FAF7F2' },
  container: { padding: 20, gap: 16 },
  eyebrow: {
    fontSize: 11,
    letterSpacing: 2,
    fontWeight: '600',
    color: '#9B5633',
  },
  title: { fontSize: 28, fontWeight: '700', color: '#1F262C' },
  subtitle: { fontSize: 14, color: '#6B6358', lineHeight: 20 },
  card: {
    backgroundColor: '#FDFCFA',
    borderRadius: 20,
    padding: 16,
    borderWidth: 1,
    borderColor: '#E8E2D6',
    gap: 12,
  },
  preview: { width: '100%', height: 210, borderRadius: 14 },
  placeholder: {
    height: 150,
    borderRadius: 14,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: '#D6CCBC',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#F2ECE1',
  },
  placeholderText: { fontSize: 13, color: '#857C6F' },
  row: { flexDirection: 'row', gap: 10 },
  secondaryBtn: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 12,
    backgroundColor: '#F2ECE1',
    alignItems: 'center',
  },
  secondaryBtnText: { fontWeight: '600', color: '#2C353D' },
  label: {
    fontSize: 12,
    fontWeight: '600',
    textTransform: 'uppercase',
    letterSpacing: 0.8,
    color: '#857C6F',
  },
  recordBtn: {
    paddingVertical: 13,
    borderRadius: 12,
    backgroundColor: '#2C353D',
    alignItems: 'center',
  },
  recordBtnActive: { backgroundColor: '#B91C1C' },
  recordBtnText: { color: '#FDFCFA', fontWeight: '600' },
  helperText: { fontSize: 12, color: '#15803D' },
  input: {
    minHeight: 80,
    borderWidth: 1,
    borderColor: '#E8E2D6',
    borderRadius: 12,
    padding: 12,
    backgroundColor: '#FAF7F2',
    color: '#1F262C',
    textAlignVertical: 'top',
  },
  submitBtn: {
    backgroundColor: '#9B5633',
    paddingVertical: 15,
    borderRadius: 16,
    alignItems: 'center',
  },
  disabled: { opacity: 0.5 },
  submitBtnText: { color: '#FDFCFA', fontSize: 15, fontWeight: '700' },
  successBanner: {
    padding: 12,
    borderRadius: 12,
    backgroundColor: '#ECFDF5',
    borderWidth: 1,
    borderColor: '#A7F3D0',
  },
  successText: { fontSize: 13, color: '#065F46', fontWeight: '500' },
  endpointHint: { fontSize: 11, color: '#857C6F', textAlign: 'center', marginTop: 4 },
});
