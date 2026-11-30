import { Component, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';

interface Source { url: string; name: string; quote: string; date: string; last_seen: string; }
interface Change { from: string; to: string; later: boolean; at: string; old_quote: string; new_quote: string; }
interface Item {
  id: number; event: string; year: number; date: string; date_start: string; date_end: string;
  passed: boolean; commitment: string; company: string | null; product: string | null;
  sources: Source[]; conflict: string | null; changes: Change[];
  corroborated_by: { url: string; quote: string } | null;
  slip: { odds: number; events: number; slips: number } | null;
}
interface Timeline {
  generated_at: string; years: number[]; events: Item[];
  slip_predictor: { ready: boolean; have?: { events: number; slips: number }; need?: { events: number; slips: number } };
  digest: { week_ending: string; text: string } | null;
}
interface Claim { text: string; events: { id: number; event: string; date: string; quote: string; url: string }[]; }

@Component({ selector: 'app-root', templateUrl: './app.html', styleUrl: './app.css' })
export class App {
  private http = inject(HttpClient);
  data = signal<Timeline | null>(null);
  failed = signal(false);
  year = signal<number | null>(null);
  filter = signal('');
  movedOnly = signal(false);
  canAsk = signal(false);
  asking = signal(false);
  claims = signal<Claim[] | null>(null);
  askError = signal('');

  shown = computed(() => {
    const words = this.filter().toLowerCase().split(/\s+/).filter(Boolean);
    return (this.data()?.events ?? []).filter(e => {
      const text = [e.event, e.company, e.product, e.date].join(' ').toLowerCase();
      return e.year === this.year() && (!this.movedOnly() || e.changes.length > 0)
        && words.every(w => text.includes(w));
    });
  });

  constructor() {
    this.http.get<Timeline>('data/timeline.json').subscribe({
      next: d => {
        this.data.set(d);
        const now = new Date().getFullYear();
        this.year.set(d.years.find(y => y >= now) ?? d.years.at(-1) ?? null);
      },
      error: () => this.failed.set(true),
    });
    // Only the local server has an API; the published page works without one.
    if (['localhost', '127.0.0.1'].includes(location.hostname)) {
      this.http.get<{ ask: boolean }>('api/health').subscribe({
        next: h => this.canAsk.set(h.ask), error: () => this.canAsk.set(false),
      });
    }
  }

  count(year: number) { return this.data()!.events.filter(e => e.year === year).length; }
  host(url: string) { return new URL(url).hostname.replace(/^www\./, ''); }
  percent(odds: number) { return Math.round(odds * 100); }

  ask(question: string) {
    if (!question.trim() || this.asking()) return;
    this.asking.set(true);
    this.askError.set('');
    this.claims.set(null);
    this.http.post<{ claims: Claim[] }>('api/ask', { question }).subscribe({
      next: r => { this.claims.set(r.claims); this.asking.set(false); },
      error: e => { this.askError.set(e.error?.error ?? 'The question could not be answered.'); this.asking.set(false); },
    });
  }
}
