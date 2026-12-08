import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

export interface Attempt {
  weight_kg: number | null;
  result: 'good' | 'fail' | null;
}

export interface Lift {
  attempts: Attempt[];
  best_kg: number | null;
}

export type Status = 'ranked' | 'guest' | 'disqualified';

export interface Lifter {
  name: string;
  sex: 'F' | 'M' | null;
  club: string;
  division: string;
  weight_class: string | null;
  equipment: string;
  status: Status;
  place: number | null;
  body_weight_kg: number | null;
  squat: Lift;
  bench: Lift;
  deadlift: Lift;
  total_kg: number | null;
  points: number | null;
  points_kind: string;
  /** 'SBD' = full power, 'B' = bench press only */
  event: 'SBD' | 'B';
  meet: string;
}

export interface MeetSummary {
  slug: string;
  title: string | null;
  federation: string | null;
  city: string | null;
  date: string | null;
  lifters: number;
  errors: number;
  warnings: number;
}

export interface ClassGroup {
  header: string;
  lifters: Lifter[];
}

export interface Meet extends MeetSummary {
  classes: ClassGroup[];
}

export interface Finding {
  code: string;
  severity: 'error' | 'warning' | 'info';
  message: string;
  row: number | null;
}

export interface RankingRow {
  rank: number;
  lifter: Lifter;
}

export interface Info {
  contact: string;
  meets: number;
  unreadable_files: number;
}

export interface ClubSummary {
  name: string;
  /** Lifters whose current club this is. */
  members: number;
  lifters: number;
  meets: number;
  last_meet: string;
}

export interface ClubMember {
  name: string;
  sex: 'F' | 'M' | null;
  current: boolean;
  results: number;
  last_meet: string;
  best_points: number | null;
}

export interface Club {
  name: string;
  members: ClubMember[];
  meets: { slug: string; lifters: number }[];
  best: { sex: 'F' | 'M'; equipment: string; rows: RankingRow[] }[];
}

export interface RankingQuery {
  sex?: 'F' | 'M' | '';
  equipment?: string;
  division?: string;
  weight_class?: string;
  event?: 'SBD' | 'B' | string;
  limit?: number;
}

export interface ExternalRecord {
  kg: number;
  lifter: string;
  date: string;
  fed: string;
  /** OpenPowerlifting meet path, e.g. "epf/1814". */
  meet: string;
}

export interface ExternalSection {
  sex: string;
  equipment: string;
  /** Local age division; '' = all ages. */
  division: string;
  title: string;
  stale: boolean;
  rows: { label: string; records: Record<string, ExternalRecord> }[];
}

export interface ExternalSnapshot {
  generated_at: string | null;
  stale_pages: number;
  sections: ExternalSection[];
}

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);

  info(): Observable<Info> {
    return this.http.get<Info>('/api/info');
  }

  externalRecords(): Observable<ExternalSnapshot> {
    return this.http.get<ExternalSnapshot>('/api/external-records');
  }

  meets(): Observable<MeetSummary[]> {
    return this.http.get<MeetSummary[]>('/api/meets');
  }

  meet(slug: string): Observable<Meet> {
    return this.http.get<Meet>(`/api/meets/${encodeURIComponent(slug)}`);
  }

  findings(slug: string): Observable<Finding[]> {
    return this.http.get<Finding[]>(`/api/meets/${encodeURIComponent(slug)}/findings`);
  }

  rankings(query: RankingQuery): Observable<RankingRow[]> {
    let params = new HttpParams();
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== '') params = params.set(key, String(value));
    }
    return this.http.get<RankingRow[]>('/api/rankings', { params });
  }

  weightClasses(query: Omit<RankingQuery, 'limit' | 'weight_class'>): Observable<string[]> {
    let params = new HttpParams();
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== '') params = params.set(key, String(value));
    }
    return this.http.get<string[]>('/api/rankings/classes', { params });
  }

  clubs(): Observable<ClubSummary[]> {
    return this.http.get<ClubSummary[]>('/api/clubs');
  }

  club(name: string): Observable<Club> {
    return this.http.get<Club>('/api/clubs/detail', { params: new HttpParams().set('name', name) });
  }

  athlete(sex: string, name: string): Observable<Lifter[]> {
    return this.http.get<Lifter[]>(
      `/api/athletes/${encodeURIComponent(sex)}/${encodeURIComponent(name)}`,
    );
  }
}
