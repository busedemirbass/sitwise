import { useEffect, useRef, useState } from 'react';
import {
  fetchDailySummary,
  fetchSessionMetrics,
  fetchSessions,
  login,
  sendAlert,
  sendFalseAlert,
  sendMetrics,
  startSession,
  DEFAULT_API_BASE,
} from '../apiClient';
import { falseClick, postureAlertRecord } from '../falseAlert';
import { buildPanel, localDateString, startOfLocalDay, type DaySample, type PanelDay } from '../panel';
import {
  addReading,
  createMetricsBuffer,
  discardOpenWindow,
  dropAccepted,
  nextBatch,
  type FrameReading,
  type MetricsBuffer,
} from '../metricsBuffer';

export type LiveMetrics = Omit<FrameReading, 'atMs'>;

/**
 * Turns live numbers into 10-second rows and keeps those rows until the server accepts them.
 * A missing network does not delete the queue. The queue holds numbers only.
 */
export function useMetricsUpload(live: boolean, reading: LiveMetrics | null, frameSeq: number) {
  const bufferRef = useRef<MetricsBuffer>(createMetricsBuffer());
  const readingRef = useRef(reading);
  const tokenRef = useRef<string | null>(null);
  const sessionRef = useRef<string | null>(null);
  const baseUrlRef = useRef(DEFAULT_API_BASE);
  const sendingRef = useRef(false);
  const holdRef = useRef(false);
  const [baseUrl, setBaseUrlState] = useState(DEFAULT_API_BASE);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [pending, setPending] = useState(0);
  const [signedIn, setSignedIn] = useState(false);
  const [note, setNote] = useState('Her 10 saniyede bir sayı satırı oluşur. Görüntü gönderilmez.');

  readingRef.current = reading;

  const syncPending = () => setPending(bufferRef.current.pending.length);

  const openSession = async (): Promise<{ ok: true; id: string } | { ok: false; message: string }> => {
    const token = tokenRef.current;
    if (!token) return { ok: false, message: 'Önce sunucu kartından giriş yap.' };
    if (sessionRef.current) return { ok: true, id: sessionRef.current };
    const opened = await startSession(baseUrlRef.current, token);
    if (!opened.ok) {
      if (opened.unauthorized) {
        tokenRef.current = null;
        sessionRef.current = null;
        setSignedIn(false);
      } else if (!opened.retry) {
        holdRef.current = true;
      }
      return { ok: false, message: opened.message };
    }
    sessionRef.current = opened.id;
    return { ok: true, id: opened.id };
  };

  const flushRef = useRef<() => Promise<void>>(async () => {});
  flushRef.current = async () => {
    if (sendingRef.current || holdRef.current) return;
    const batch = nextBatch(bufferRef.current);
    const waiting = bufferRef.current.pending.length;
    if (waiting === 0) return;
    if (batch.length === 0) {
      setNote('Satırlar kuyrukta. Kırpma ölçülmediği için uydurma 0 gönderilmiyor.');
      return;
    }
    const token = tokenRef.current;
    if (!token) {
      setNote(`Giriş yok. ${waiting} satır kuyrukta bekliyor.`);
      return;
    }
    sendingRef.current = true;
    try {
      const opened = await openSession();
      if (!opened.ok) {
        if (!tokenRef.current) setSignedIn(false);
        setNote(`${opened.message} ${waiting} satır kuyrukta.`);
        return;
      }
      const sent = await sendMetrics(baseUrlRef.current, token, opened.id, batch);
      if (!sent.ok) {
        if (sent.unauthorized) {
          tokenRef.current = null;
          sessionRef.current = null;
          setSignedIn(false);
        }
        if (!sent.retry) holdRef.current = true;
        setNote(`${sent.message} ${bufferRef.current.pending.length} satır kuyrukta.`);
        return;
      }
      bufferRef.current = dropAccepted(bufferRef.current, batch, sent.accepted);
      syncPending();
      setNote(`${sent.accepted} satır sunucuya gitti. Kuyrukta ${bufferRef.current.pending.length} satır var.`);
    } finally {
      sendingRef.current = false;
    }
  };

  useEffect(() => {
    if (!live) {
      bufferRef.current = discardOpenWindow(bufferRef.current);
      return;
    }
    const current = readingRef.current;
    if (!current) return;
    bufferRef.current = addReading(bufferRef.current, { ...current, atMs: Date.now() });
    syncPending();
    if (bufferRef.current.pending.length > 0) void flushRef.current();
  }, [live, frameSeq]);

  useEffect(() => {
    const onOnline = () => void flushRef.current();
    window.addEventListener('online', onOnline);
    const id = window.setInterval(() => void flushRef.current(), 5_000);
    return () => {
      window.removeEventListener('online', onOnline);
      window.clearInterval(id);
    };
  }, []);

  const setBaseUrl = (value: string) => {
    baseUrlRef.current = value;
    setBaseUrlState(value);
  };

  const signIn = async () => {
    holdRef.current = false;
    const result = await login(baseUrlRef.current, email, password);
    setPassword('');
    if (!result.ok) {
      setNote(result.message);
      return;
    }
    tokenRef.current = result.token;
    sessionRef.current = null;
    setSignedIn(true);
    setNote('Giriş yapıldı. Bekleyen satırlar gönderilecek.');
    void flushRef.current();
  };

  const savePostureAlert = async (): Promise<{ ok: true; alertId: string } | { ok: false; message: string }> => {
    const token = tokenRef.current;
    const opened = await openSession();
    if (!opened.ok || !token)
      return { ok: false, message: opened.ok ? 'Önce sunucu kartından giriş yap.' : opened.message };
    const sent = await sendAlert(baseUrlRef.current, token, postureAlertRecord(opened.id, new Date()));
    if (!sent.ok) {
      if (sent.unauthorized) {
        tokenRef.current = null;
        sessionRef.current = null;
        setSignedIn(false);
      }
      return { ok: false, message: sent.message };
    }
    return { ok: true, alertId: sent.alertId };
  };

  const markAlertFalse = async (alertId: string): Promise<{ ok: true } | { ok: false; message: string }> => {
    const token = tokenRef.current;
    if (!token) return { ok: false, message: 'Önce sunucu kartından giriş yap.' };
    const sent = await sendFalseAlert(baseUrlRef.current, token, falseClick(alertId));
    if (!sent.ok) {
      if (sent.unauthorized) {
        tokenRef.current = null;
        sessionRef.current = null;
        setSignedIn(false);
      }
      return { ok: false, message: sent.message };
    }
    return { ok: true };
  };

  const loadToday = async (): Promise<{ ok: true; day: PanelDay } | { ok: false; message: string }> => {
    const token = tokenRef.current;
    if (!token) return { ok: false, message: 'Önce sunucu kartından giriş yap.' };
    const now = new Date();
    const summary = await fetchDailySummary(baseUrlRef.current, token, localDateString(now));
    if (!summary.ok) {
      if (summary.unauthorized) {
        tokenRef.current = null;
        sessionRef.current = null;
        setSignedIn(false);
      }
      return { ok: false, message: summary.message };
    }
    const sessions = await fetchSessions(baseUrlRef.current, token);
    if (!sessions.ok) return { ok: false, message: sessions.message };
    const start = startOfLocalDay(now);
    const end = new Date(start.getTime() + 24 * 60 * 60 * 1000);
    const overlapping = sessions.sessions.filter((session) => {
      const started = new Date(session.started_at).getTime();
      const ended = session.ended_at ? new Date(session.ended_at).getTime() : now.getTime();
      return started < end.getTime() && ended >= start.getTime();
    });
    const samples: DaySample[] = [];
    for (const session of overlapping) {
      const page = await fetchSessionMetrics(
        baseUrlRef.current,
        token,
        session.id,
        start.toISOString(),
        end.toISOString(),
      );
      if (!page.ok) return { ok: false, message: page.message };
      samples.push(
        ...page.samples.map((sample) => ({
          ts: sample.ts,
          neckRatio: sample.neck_ratio,
          shoulderTilt: sample.shoulder_tilt,
          distanceCm: sample.distance_cm,
          state: sample.state,
        })),
      );
    }
    return {
      ok: true,
      day: buildPanel(
        {
          score: summary.body.score,
          goodMinutes: summary.body.good_minutes,
          alertCount: summary.body.alert_count,
          avgBlink: summary.body.avg_blink,
        },
        samples,
        now,
      ),
    };
  };

  return {
    baseUrl,
    setBaseUrl,
    email,
    setEmail,
    password,
    setPassword,
    pending,
    signedIn,
    note,
    signIn,
    savePostureAlert,
    markAlertFalse,
    loadToday,
  };
}
