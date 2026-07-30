import React, { useState, useEffect } from 'react';
import { View, Text, StyleSheet, ActivityIndicator, TouchableOpacity, Alert, Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import NetInfo from '@react-native-community/netinfo';

interface Option { id: string; text: string; }
interface Question { id: string; text: string; options: Option[]; }
interface Quiz { id: string; title: string; questions: Question[]; }

// Automatically adjusts the API target based on whether you're previewing in a browser or on mobile
const API_BASE_URL = Platform.OS === 'web'
  ? 'http://localhost:8000/api/v1'
  : 'http://192.168.X.XX:8000/api/v1'; // <-- Replace with your Windows IPv4 Address

export default function QuizScreen() {
  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [loading, setLoading] = useState(true);
  const [isOnline, setIsOnline] = useState<boolean | null>(true);
  const [selectedAnswers, setSelectedAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<{ score: number, total: number } | null>(null);

  useEffect(() => {
    // 1. Monitor network connectivity state changes
    const unsubscribe = NetInfo.addEventListener(state => {
      setIsOnline(state.isConnected);
    });

    loadQuizData();

    return () => unsubscribe();
  }, [isOnline]);

  const loadQuizData = async () => {
    setLoading(true);
    
    // If online, attempt to fetch fresh data from FastAPI
    if (isOnline) {
      try {
        const response = await fetch(`${API_BASE_URL}/quizzes/q1`);
        const data = await response.json();
        setQuiz(data);
        // Cache the freshly grabbed quiz data for offline use later
        await AsyncStorage.setItem('@cached_quiz', JSON.stringify(data));
      } catch (err) {
        console.log("Online fetch failed, falling back to cache...", err);
        await loadFromCache();
      }
    } else {
      // If completely offline right from the start, pull from local storage
      await loadFromCache();
    }
    setLoading(false);
  };

  const loadFromCache = async () => {
    const cachedData = await AsyncStorage.getItem('@cached_quiz');
    if (cachedData) {
      setQuiz(JSON.parse(cachedData));
    } else {
      setQuiz(null);
    }
  };

  const handleSelect = (questionId: string, optionId: string) => {
    setSelectedAnswers(prev => ({ ...prev, [questionId]: optionId }));
  };

  const handleSubmit = async () => {
    if (!quiz) return;
    
    const answers = Object.entries(selectedAnswers).map(([question_id, selected_option_id]) => ({
        question_id,
        selected_option_id
    }));

    const payload = { quiz_id: quiz.id, answers };

    if (isOnline) {
      try {
        const response = await fetch(`${API_BASE_URL}/quizzes/${quiz.id}/submit`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
        const data = await response.json();
        setResult(data);
      } catch (error) {
        Alert.alert("Error", "Could not connect to server to score quiz.");
      }
    } else {
      // OFFLINE MODE: Store the answers safely on the device
      await AsyncStorage.setItem('@queued_submission', JSON.stringify(payload));
      Alert.alert(
        "Offline Mode", 
        "You are currently offline. Your answers have been saved locally and will sync when you regain connection."
      );
    }
  };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" /></View>;
  
  if (!quiz) return (
    <View style={styles.center}>
      <Text>No internet connection and no cached data found.</Text>
      <TouchableOpacity style={styles.optionButton} onPress={loadQuizData}>
        <Text>Retry</Text>
      </TouchableOpacity>
    </View>
  );

  if (result) {
    return (
      <View style={styles.center}>
        <Text style={styles.title}>You scored: {result.score} / {result.total}</Text>
      </View>
    );
  }

  return (
    <View style={styles.container}>
      {/* Network Status Banner */}
      {!isOnline && (
        <View style={styles.offlineBanner}>
          <Text style={styles.offlineText}>Running in Offline Mode</Text>
        </View>
      )}

      <Text style={styles.title}>{quiz.title}</Text>
      {quiz.questions.map(q => (
        <View key={q.id} style={styles.questionContainer}>
          <Text style={styles.questionText}>{q.text}</Text>
          {q.options.map(opt => {
            const isSelected = selectedAnswers[q.id] === opt.id;
            return (
              <TouchableOpacity 
                key={opt.id} 
                style={[styles.optionButton, isSelected && styles.selectedOption]}
                onPress={() => handleSelect(q.id, opt.id)}
              >
                <Text style={isSelected ? styles.selectedOptionText : styles.optionText}>
                  {opt.text}
                </Text>
              </TouchableOpacity>
            );
          })}
        </View>
      ))}
      <TouchableOpacity style={styles.submitButton} onPress={handleSubmit}>
         <Text style={styles.submitButtonText}>
           {isOnline ? "Submit Quiz" : "Save Answers Offline"}
         </Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 20, backgroundColor: '#fff' },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 20 },
  title: { fontSize: 24, fontWeight: 'bold', marginVertical: 20 },
  offlineBanner: { backgroundColor: '#ffc107', padding: 8, borderRadius: 6, alignItems: 'center' },
  offlineText: { color: '#000', fontWeight: 'bold' },
  questionContainer: { marginBottom: 24 },
  questionText: { fontSize: 18, marginBottom: 12 },
  optionButton: { padding: 12, borderWidth: 1, borderColor: '#ccc', borderRadius: 8, marginBottom: 8 },
  selectedOption: { backgroundColor: '#007bff', borderColor: '#007bff' },
  optionText: { fontSize: 16, color: '#333' },
  selectedOptionText: { fontSize: 16, color: '#fff' },
  submitButton: { backgroundColor: '#28a745', padding: 16, borderRadius: 8, alignItems: 'center' },
  submitButtonText: { color: '#fff', fontSize: 18, fontWeight: 'bold' }
});