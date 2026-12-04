import type { HourBar, PanelDay } from './panel';
import { formatMinutes } from './panel';

type DashboardProps = {
  signedIn: boolean;
  day: PanelDay | null;
  note: string | null;
  onRefresh: () => void;
  onOpenLive: () => void;
};

function stack(bar: HourBar): HourBar {
  if (bar.good + bar.watch + bar.bad + bar.empty === 0) return { ...bar, empty: 1 };
  return bar;
}

export function Dashboard({ signedIn, day, note, onRefresh, onOpenLive }: DashboardProps) {
  return (
    <section className="dashboard">
      <div className="dashboard-head">
        <div>
          <h1>Bugün</h1>
          <p className="small">{day ? day.dateLabel : 'Giriş yapılınca bugünün ölçümleri gelir.'}</p>
        </div>
        <button type="button" onClick={onOpenLive}>
          Ölçüm ekranı
        </button>
      </div>
      {!signedIn && <p>Skoru görmek için ölçüm ekranındaki sunucu kartından giriş yap.</p>}
      {signedIn && !day && <p>Bugünün özeti yükleniyor.</p>}
      {day && (
        <>
          <div className="dashboard-stats">
            <article className="score-card">
              <span>Günlük skor</span>
              <strong>
                {day.score}
                <small>/100</small>
              </strong>
            </article>
            <div className="stat-grid">
              <article>
                <span>İyi duruş</span>
                <strong>{formatMinutes(day.goodMinutes)}</strong>
              </article>
              <article>
                <span>Uyarı</span>
                <strong>{day.alertCount}</strong>
              </article>
              <article>
                <span>Kırpma</span>
                <strong>{day.avgBlink.toFixed(0)} / dk</strong>
              </article>
              <article>
                <span>Ortalama mesafe</span>
                <strong>{day.avgDistanceCm == null ? '—' : `${Math.round(day.avgDistanceCm)} cm`}</strong>
              </article>
            </div>
          </div>
          <section className="hour-card" aria-label="Saat saat">
            <div className="hour-head">
              <strong>Saat saat</strong>
              <div className="legend">
                <span>
                  <i className="swatch good" /> İyi
                </span>
                <span>
                  <i className="swatch watch" /> Dikkat
                </span>
                <span>
                  <i className="swatch bad" /> Dik otur
                </span>
                <span>
                  <i className="swatch empty" /> Ölçülmedi
                </span>
              </div>
            </div>
            <div className="hour-row">
              {day.hours.map((bar) => {
                const parts = stack(bar);
                return (
                  <div key={bar.label} className="hour">
                    <div className="hour-stack">
                      <span className="good" style={{ flex: parts.good }} />
                      <span className="watch" style={{ flex: parts.watch }} />
                      <span className="bad" style={{ flex: parts.bad }} />
                      <span className="empty" style={{ flex: parts.empty }} />
                    </div>
                    <span>{bar.label}</span>
                  </div>
                );
              })}
            </div>
          </section>
        </>
      )}
      {note && <p className="small">{note}</p>}
      {signedIn && (
        <button type="button" onClick={onRefresh}>
          Yenile
        </button>
      )}
    </section>
  );
}
