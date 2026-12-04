import { useEffect, useRef, useState } from 'react';
import type { AppSettings } from '../../shared/ipc';
import type { CalibrationSample } from './calibration';
import { useCalibration } from './hooks/useCalibration';
import { useCamera } from './hooks/useCamera';
import { useMediaPipe } from './hooks/useMediaPipe';
import { useMetricsUpload } from './hooks/useMetricsUpload';
import { useRecording } from './hooks/useRecording';
import { POSTURE_ALERT_TEXT } from '../../shared/postureAlert';
import { emptyAlertMemory, observeAlert } from './alert';
import { Dashboard } from './Dashboard';
import { deskAdvice } from './deskAdvice';
import { POSTURE_TEXT, predictModel, ruleSentence } from './modelRunner';
import type { PanelDay } from './panel';

/**
 * SW-007 iskelet arayüzü ve SW-008 MediaPipe FPS / çıkarım ölçümü.
 */
export function App() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const paused = settings?.paused ?? false;
  const { videoRef, status: cameraStatus, error: cameraError, resolution } = useCamera(!paused);
  const {
    fps,
    inferenceTimeMs,
    ready,
    neckRatio,
    shoulderTilt,
    distanceCm,
    noseShoulderDrop,
    frameSeq,
    ear,
    blinksInLastMinute,
  } = useMediaPipe(videoRef, cameraStatus === 'live');
  const live = ready && cameraStatus === 'live';
  const sample: CalibrationSample | null =
    live && neckRatio != null && shoulderTilt != null && distanceCm != null && noseShoulderDrop != null
      ? { neckRatio, shoulderTilt, distanceCm, noseShoulderDrop }
      : null;
  const calibration = useCalibration(live, sample, frameSeq);
  const recording = useRecording(live, live ? { neckRatio, shoulderTilt, distanceCm, noseShoulderDrop } : null);
  const upload = useMetricsUpload(
    live,
    live && neckRatio != null && shoulderTilt != null && distanceCm != null
      ? { neckRatio, shoulderTilt, distanceCm, blinksPerMin: blinksInLastMinute }
      : null,
    frameSeq,
  );

  useEffect(() => {
    void window.sitwise.getSettings().then(setSettings);
    return window.sitwise.onPausedChanged((p) => setSettings((s) => (s ? { ...s, paused: p } : s)));
  }, []);

  const guess =
    live && neckRatio != null && shoulderTilt != null && noseShoulderDrop != null && distanceCm != null
      ? predictModel(neckRatio, shoulderTilt, noseShoulderDrop, distanceCm)
      : null;
  const rule =
    live && neckRatio != null && shoulderTilt != null && noseShoulderDrop != null
      ? ruleSentence(neckRatio, shoulderTilt, noseShoulderDrop, calibration.profile?.noseShoulderDropMean ?? null)
      : null;
  const alertsOn = live && calibration.phase !== 'running' && recording.phase !== 'running';
  const alertMemory = useRef(emptyAlertMemory);
  const [lastAlert, setLastAlert] = useState<string | null>(null);
  const [alertId, setAlertId] = useState<string | null>(null);
  const [alertNote, setAlertNote] = useState<string | null>(null);
  const [markedFalse, setMarkedFalse] = useState(false);
  const saveAlertRef = useRef(upload.savePostureAlert);
  saveAlertRef.current = upload.savePostureAlert;
  const pendingSave = useRef<Promise<string | null> | null>(null);

  useEffect(() => {
    if (!alertsOn) {
      alertMemory.current = emptyAlertMemory;
      return;
    }
    if (!guess) return;
    const decision = observeAlert(alertMemory.current, guess.posture, guess.probability, Date.now());
    alertMemory.current = decision.memory;
    if (!decision.notify) return;
    setLastAlert(POSTURE_ALERT_TEXT[decision.notify]);
    setAlertId(null);
    setMarkedFalse(false);
    setAlertNote(null);
    void window.sitwise.showPostureAlert(decision.notify);
    pendingSave.current = saveAlertRef.current().then((saved) => {
      if (!saved.ok) {
        setAlertNote(saved.message);
        return null;
      }
      setAlertId(saved.alertId);
      return saved.alertId;
    });
  }, [alertsOn, frameSeq, guess]);

  const markFalse = async () => {
    let id = alertId ?? (await pendingSave.current);
    if (!id) {
      const saved = await upload.savePostureAlert();
      if (!saved.ok) {
        setAlertNote(saved.message);
        return;
      }
      id = saved.alertId;
      setAlertId(id);
    }
    const marked = await upload.markAlertFalse(id);
    if (!marked.ok) {
      setAlertNote(marked.message);
      return;
    }
    setMarkedFalse(true);
    setAlertNote('Yanlış uyarı sunucuya kaydedildi.');
  };

  const [view, setView] = useState<'panel' | 'live'>('panel');
  const [panelDay, setPanelDay] = useState<PanelDay | null>(null);
  const [panelNote, setPanelNote] = useState<string | null>(null);
  const loadTodayRef = useRef(upload.loadToday);
  loadTodayRef.current = upload.loadToday;

  const refreshPanel = () => {
    if (!upload.signedIn) {
      setPanelDay(null);
      setPanelNote(null);
      return;
    }
    setPanelNote(null);
    void loadTodayRef.current().then((result) => {
      if (!result.ok) {
        setPanelNote(result.message);
        return;
      }
      setPanelDay(result.day);
    });
  };

  useEffect(() => {
    if (view !== 'panel') return;
    refreshPanel();
    // The loader identity changes every render. The ref keeps this to one fetch per view or sign-in.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, upload.signedIn]);

  const togglePause = async () => setSettings(await window.sitwise.setPaused(!paused));
  const toggleAutoStart = async () => settings && setSettings(await window.sitwise.setAutoStart(!settings.autoStart));

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo" aria-hidden>
            ◉
          </span>
          SitWise
        </div>
        <div className="topbar-actions">
          <button type="button" onClick={() => setView('panel')}>
            Panel
          </button>
          <button type="button" onClick={() => setView('live')}>
            Ölçüm
          </button>
          <span className={`pill ${paused ? 'pill-warn' : 'pill-ok'}`}>{paused ? 'Duraklatıldı' : 'İzleniyor'}</span>
          <button onClick={togglePause}>{paused ? 'Devam et' : 'Duraklat'}</button>
        </div>
      </header>

      {view === 'panel' && (
        <Dashboard
          signedIn={upload.signedIn}
          day={panelDay}
          note={panelNote}
          onRefresh={refreshPanel}
          onOpenLive={() => setView('live')}
        />
      )}
      <main className={view === 'panel' ? 'layout live-kept' : 'layout'}>
        <section className="stage">
          <div className="video-wrap">
            <video ref={videoRef} className="mirror" playsInline muted />
            {cameraStatus !== 'live' && (
              <div className="video-placeholder">
                {paused && 'İzleme duraklatıldı — kamera kapalı.'}
                {!paused && cameraStatus === 'starting' && 'Kamera açılıyor…'}
                {cameraStatus === 'denied' && 'Kamera izni verilmedi. Sistem ayarlarından SitWise’a kamera izni verin.'}
                {cameraStatus === 'error' && `Kamera açılamadı: ${cameraError}`}
              </div>
            )}
          </div>
          <p className="privacy">
            Görüntü yalnızca bu bilgisayarda, bellekte işlenir. Hiçbir kare kaydedilmez veya gönderilmez.
          </p>
        </section>

        <aside className="side">
          <section className="card">
            <h2>Kamera</h2>
            <dl className="metrics">
              <dt>Durum</dt>
              <dd>{cameraStatus}</dd>
              <dt>Çözünürlük</dt>
              <dd>{resolution || '—'}</dd>
              <dt>FPS</dt>
              <dd>{live ? fps.toFixed(1) : '—'}</dd>
              <dt>Çıkarım</dt>
              <dd>{live ? `${inferenceTimeMs.toFixed(1)} ms` : '—'}</dd>
              <dt>Boyun</dt>
              <dd>{live && neckRatio != null ? neckRatio.toFixed(2) : '—'}</dd>
              <dt>Omuz</dt>
              <dd>{live && shoulderTilt != null ? shoulderTilt.toFixed(2) : '—'}</dd>
              <dt>Mesafe</dt>
              <dd>{live && distanceCm != null ? `${Math.round(distanceCm)} cm` : '—'}</dd>
              <dt>Kural</dt>
              <dd>{rule ?? '—'}</dd>
              <dt>Model</dt>
              <dd>{guess ? POSTURE_TEXT[guess.posture] : '—'}</dd>
              <dt>Son uyarı</dt>
              <dd>
                {lastAlert ?? '—'}
                {lastAlert && !markedFalse && (
                  <button type="button" onClick={() => void markFalse()} style={{ marginLeft: 8 }}>
                    Yanlış uyarı
                  </button>
                )}
                {alertNote && <div className="small">{alertNote}</div>}
              </dd>
              <dt>Model mesafesi</dt>
              <dd>{guess ? `${Math.round(guess.distanceCm)} cm` : '—'}</dd>
              <dt>Baş yüksekliği</dt>
              <dd>{live && noseShoulderDrop != null ? noseShoulderDrop.toFixed(2) : '—'}</dd>
              <dt>Göz</dt>
              <dd>{live && ear != null ? ear.toFixed(2) : '—'}</dd>
              <dt>Kırpma</dt>
              <dd>{live ? blinksInLastMinute : '—'}</dd>
              <dt>Platform</dt>
              <dd>{settings?.platform ?? '—'}</dd>
            </dl>
          </section>
          <section className="card">
            <h2>Kalibrasyon</h2>
            <p className="muted small">
              Dik otur, omuzların görünsün ve ekrana bak. 5 saniye sürer. Görüntü kaydedilmez.
            </p>
            {calibration.phase === 'running' && (
              <>
                <p>Dik otur ve hareketsiz kal. {calibration.secondsLeft} sn</p>
                <div className="progress" aria-hidden>
                  <div style={{ width: `${calibration.progress * 100}%` }} />
                </div>
              </>
            )}
            {calibration.phase === 'saved' && calibration.profile && (
              <div className="banner banner-ok" role="status">
                Kalibrasyon kaydedildi. Bu dik duruş senin referansın. Mesafe{' '}
                {Math.round(calibration.profile.distanceCm)} cm, baş yüksekliği{' '}
                {calibration.profile.noseShoulderDropMean.toFixed(2)}.
                {live && noseShoulderDrop != null && (
                  <> Baş farkı {(noseShoulderDrop - calibration.profile.noseShoulderDropMean).toFixed(2)}.</>
                )}
                <ul>
                  {deskAdvice(calibration.profile).map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              </div>
            )}
            {calibration.phase === 'rejected' && calibration.reason === 'slouch' && (
              <div className="banner banner-error" role="status">
                Kambur görünüyorsun. Dik oturup tekrar dene.
              </div>
            )}
            {calibration.phase === 'rejected' && calibration.reason === 'incomplete' && (
              <div className="banner banner-error" role="status">
                Omuzlar bu 5 saniyede okunamadı. Dik oturup kameraya dön ve tekrar dene.
              </div>
            )}
            <div className="topbar-actions" style={{ marginTop: 10 }}>
              {calibration.phase === 'running' ? (
                <button type="button" onClick={calibration.cancel}>
                  İptal
                </button>
              ) : (
                <button type="button" onClick={calibration.start} disabled={!live}>
                  {calibration.phase === 'rejected' ? 'Tekrar dene' : 'Kalibrasyonu başlat'}
                </button>
              )}
            </div>
          </section>
          <section className="card">
            <h2>Kayıt</h2>
            <p className="muted small">
              Komutlar sırayla görünür. Her komutta saniyede yaklaşık beş sayı satırı yazılır. Görüntü yazılmaz.
            </p>
            {recording.phase !== 'running' && (
              <div className="stack">
                <input
                  className="field"
                  value={recording.personCode}
                  onChange={(event) => recording.setPersonCode(event.target.value)}
                  aria-label="Kişi kodu"
                />
                <input
                  className="field"
                  value={recording.session}
                  onChange={(event) => recording.setSession(event.target.value)}
                  aria-label="Oturum"
                />
                <select
                  value={recording.camera}
                  onChange={(event) => recording.setCamera(event.target.value === 'harici' ? 'harici' : 'laptop')}
                  aria-label="Kamera"
                >
                  <option value="laptop">Kamera: laptop</option>
                  <option value="harici">Kamera: harici</option>
                </select>
                <select
                  value={recording.glasses}
                  onChange={(event) => recording.setGlasses(event.target.value === 'var' ? 'var' : 'yok')}
                  aria-label="Gözlük"
                >
                  <option value="yok">Gözlük: yok</option>
                  <option value="var">Gözlük: var</option>
                </select>
                <select
                  value={recording.light}
                  onChange={(event) => recording.setLight(event.target.value === 'zayif' ? 'zayif' : 'iyi')}
                  aria-label="Işık"
                >
                  <option value="iyi">Işık: iyi</option>
                  <option value="zayif">Işık: zayıf</option>
                </select>
              </div>
            )}
            {recording.phase === 'running' && (
              <>
                <p className="command">{recording.step.prompt}</p>
                <p className="small">
                  {recording.secondsLeft} sn · adım {recording.stepNumber}/{recording.stepCount} · etiket{' '}
                  {recording.step.label}
                  {recording.step.rulerCm != null ? ` · cetvel ${recording.step.rulerCm} cm` : ''}
                </p>
              </>
            )}
            {recording.savedPath && (
              <p className="small">
                {recording.rowCount} satır. {recording.savedPath}
              </p>
            )}
            <p className="small">{recording.note}</p>
            <div className="topbar-actions" style={{ marginTop: 10 }}>
              {recording.phase === 'running' ? (
                <button type="button" onClick={recording.cancel}>
                  İptal
                </button>
              ) : (
                <button type="button" onClick={recording.start} disabled={!recording.canStart}>
                  Kaydı başlat
                </button>
              )}
              {recording.phase === 'saved' && (
                <button type="button" onClick={() => void recording.removeSaved()}>
                  Dosyayı sil
                </button>
              )}
            </div>
          </section>
          <section className="card">
            <h2>Sunucu</h2>
            <p className="muted small">
              Sayılar 10 saniyede bir satır olur. İnternet kesilirse satır bekler, gelince gönderilir.
            </p>
            <div className="stack">
              <input
                className="field"
                value={upload.baseUrl}
                onChange={(event) => upload.setBaseUrl(event.target.value)}
                aria-label="Sunucu adresi"
              />
              <input
                className="field"
                value={upload.email}
                onChange={(event) => upload.setEmail(event.target.value)}
                aria-label="E-posta"
                autoComplete="username"
              />
              <input
                className="field"
                type="password"
                value={upload.password}
                onChange={(event) => upload.setPassword(event.target.value)}
                aria-label="Şifre"
                autoComplete="current-password"
              />
              <button type="button" onClick={() => void upload.signIn()} disabled={upload.signedIn}>
                {upload.signedIn ? 'Giriş yapıldı' : 'Giriş'}
              </button>
            </div>
            <dl className="metrics">
              <dt>Kuyruk</dt>
              <dd>{upload.pending}</dd>
            </dl>
            <p className="small">{upload.note}</p>
          </section>
          <section className="card">
            <h2>Arka plan</h2>
            <p className="muted small">
              Pencereyi kapatınca SitWise tepside çalışmaya devam eder. Tamamen kapatmak için tepsi simgesi → Çıkış.
            </p>
            <label className="row">
              <input
                type="checkbox"
                checked={settings?.autoStart ?? false}
                disabled={!settings?.autoStartSupported}
                onChange={toggleAutoStart}
              />
              Bilgisayar açılınca başlat
              {settings && !settings.autoStartSupported && <span className="muted small"> (bu platformda yok)</span>}
            </label>
          </section>
        </aside>
      </main>
    </div>
  );
}
