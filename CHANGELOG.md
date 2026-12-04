# Changelog

## [v0.5.0] - 2026-12-06

### Sunucu (Track B — `apps/server`)
- Kimlik doğrulama (`/auth/register`, `/auth/login`, `/auth/me`, `/auth/logout`), çalışma oturumları (`/sessions`), metrik alımı (`/metrics`) ve kalibrasyon (`/calibration`) uçları.
- Uyarı ve yanlış pozitif geri bildirimi uçları (`/alerts`, `/feedback`) (SW-037).
- Günlük özet servisi ve skor v1 (`/summaries/daily`, `/summaries/range`) (SW-038).
- 3 yanlış uyarıdan sonra karar eşiğini kaydıran öğrenen eşik servisi (`/thresholds`, `/thresholds/adapt`) (SW-046).
- Uçtan uca entegrasyon test paketi (SW-051).

### İstemci ve ML (Track A & ML)
- Electron + React + Vite + TypeScript masaüstü istemcisi, yerel MediaPipe landmark çıkarımı, göz kırpma sayacı ve 5 sn kalibrasyon.
- UTA-RLDD dakika özellikleri çıkarımı (SW-080) ve duruş/mesafe model karşılaştırması (SW-076).
- Gönüllü test protokolü (10 dk kayıt modu + serbest kullanım + SUS + açık rıza) ve SUS puanlayıcı (SW-049).
