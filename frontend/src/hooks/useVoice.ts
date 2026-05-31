import { useCallback, useRef, useState } from "react";
import { transcribeAudio } from "../api";

export type VoiceStatus = "idle" | "listening" | "processing" | "speaking";

export function useVoice() {
  const [status, setStatus] = useState<VoiceStatus>("idle");
  const [timer, setTimer] = useState(0);
  const [interim, setInterim] = useState("");
  const mediaRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const interimRef = useRef("");
  const timerRef = useRef<number | null>(null);
  const recognitionRef = useRef<SpeechRecognition | null>(null);

  const startTimer = () => {
    setTimer(0);
    timerRef.current = window.setInterval(() => setTimer((t) => t + 1), 1000);
  };

  const stopTimer = () => {
    if (timerRef.current) clearInterval(timerRef.current);
  };

  const startBrowserRecognition = useCallback(
    (onResult: (text: string) => void) => {
      const SR =
        window.SpeechRecognition || (window as unknown as { webkitSpeechRecognition?: typeof SpeechRecognition }).webkitSpeechRecognition;
      if (!SR) return false;

      const rec = new SR();
      rec.continuous = true;
      rec.interimResults = true;
      rec.lang = "hi-IN";

      rec.onresult = (event: SpeechRecognitionEvent) => {
        let final = "";
        let interimText = "";
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const t = event.results[i][0].transcript;
          if (event.results[i].isFinal) final += t;
          else interimText += t;
        }
        setInterim(interimText);
        interimRef.current = interimText || final;
        if (final.trim()) onResult(final.trim());
      };
      rec.onerror = () => setStatus("idle");
      rec.onend = () => {
        if (status === "listening") setStatus("idle");
      };
      rec.start();
      recognitionRef.current = rec;
      return true;
    },
    [status]
  );

  const startRecording = useCallback(
    async (onTranscript: (text: string) => void) => {
      setInterim("");
      interimRef.current = "";
      setStatus("listening");
      startTimer();

      const browserOk = startBrowserRecognition((text) => {
        setInterim(text);
      });

      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const recorder = new MediaRecorder(stream);
        chunksRef.current = [];
        recorder.ondataavailable = (e) => {
          if (e.data.size > 0) chunksRef.current.push(e.data);
        };
        recorder.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          stopTimer();
          recognitionRef.current?.stop();
          const blob = new Blob(chunksRef.current, { type: "audio/webm" });
          const interimText = interimRef.current.trim();
          if (blob.size < 1000 && interimText) {
            onTranscript(interimText);
            setStatus("idle");
            setInterim("");
            return;
          }
          setStatus("processing");
          try {
            const result = await transcribeAudio(blob);
            onTranscript(result.text);
          } catch {
            if (interimText) onTranscript(interimText);
            else if (!browserOk) {
              throw new Error("Microphone transcription unavailable");
            }
          } finally {
            setStatus("idle");
            setInterim("");
            interimRef.current = "";
          }
        };
        mediaRef.current = recorder;
        recorder.start();
      } catch {
        if (!browserOk) {
          setStatus("idle");
          stopTimer();
          throw new Error("Microphone permission denied");
        }
      }
    },
    [interim, startBrowserRecognition]
  );

  const stopRecording = useCallback(() => {
    if (mediaRef.current?.state === "recording") {
      mediaRef.current.stop();
    } else {
      recognitionRef.current?.stop();
      setStatus("idle");
      stopTimer();
    }
  }, []);

  const cancelRecording = useCallback(() => {
    recognitionRef.current?.stop();
    if (mediaRef.current?.state === "recording") {
      mediaRef.current.onstop = null;
      mediaRef.current.stop();
    }
    chunksRef.current = [];
    setStatus("idle");
    setInterim("");
    stopTimer();
  }, []);

  return {
    status,
    timer,
    interim,
    startRecording,
    stopRecording,
    cancelRecording,
    setStatus,
  };
}
