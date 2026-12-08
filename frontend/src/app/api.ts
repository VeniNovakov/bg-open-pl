import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { Observable, tap } from 'rxjs';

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
  /** Null for a new club with no results. */
  last_meet: string | null;
}

export interface ClubMember {
  name: string;
  sex: 'F' | 'M' | null;
  current: boolean;
  results: number;
  /** Null for someone an owner moved here. */
  last_meet: string | null;
  best_points: number | null;
}

export interface Club {
  name: string;
  /** Other spellings merged into this club. */
  also: string[];
  members: ClubMember[];
  meets: { slug: string; lifters: number }[];
  best: { sex: 'F' | 'M'; equipment: string; rows: RankingRow[] }[];
}

export interface Me {
  /** False when the server runs without accounts. */
  enabled: boolean;
  user: {
    email: string;
    is_admin: boolean;
    /** Set once a claim is approved. */
    lifter: { sex: string; name: string } | null;
  } | null;
}

export interface ClaimStatus {
  claimed: boolean;
  mine: 'pending' | 'approved' | 'rejected' | null;
  can_claim: boolean;
}

export interface AdminClaim {
  id: number;
  status: 'pending' | 'approved';
  email: string;
  sex: string;
  name: string;
  /** False when no result has this name any more. */
  found: boolean;
  created_at: string;
}

export interface ClubMove {
  id: number;
  status: 'pending' | 'approved';
  lifter: string;
  from: string;
  to: string;
  moved_on: string;
}

export interface MyClubs {
  clubs: { name: string; merged: string[] }[];
  moves: (ClubMove & { can_accept: boolean })[];
  waiting_new: string[];
  all_clubs: string[];
}

export interface AdminClubs {
  requests: { id: number; email: string; name: string; new: boolean }[];
  owners: { club: string; club_id: number; email: string; user_id: number }[];
  moves: ClubMove[];
  log: { at: string; email: string | null; action: string }[];
}

/** The server refuses account changes without it (CSRF protection). */
const OWN_PAGE = { headers: { 'X-Requested-With': 'bgopl' } };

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
  /** Counts claim changes, so the header can ask /api/me again. */
  readonly claimsChanged = signal(0);

  private noteClaimChange<T>() {
    return tap<T>(() => this.claimsChanged.update((n) => n + 1));
  }

  info(): Observable<Info> {
    return this.http.get<Info>('/api/info');
  }

  me(): Observable<Me> {
    return this.http.get<Me>('/api/me');
  }

  register(): Observable<void> {
    return this.http.post<void>('/api/auth/register', { age_confirmed: true }, OWN_PAGE);
  }

  logout(): Observable<void> {
    return this.http.post<void>('/api/auth/logout', null, OWN_PAGE);
  }

  claimStatus(sex: string, name: string): Observable<ClaimStatus> {
    const params = new HttpParams().set('sex', sex).set('name', name);
    return this.http.get<ClaimStatus>('/api/claims/lifter', { params });
  }

  claim(sex: string, name: string): Observable<unknown> {
    return this.http.post('/api/claims', { sex, name }, OWN_PAGE);
  }

  withdrawClaim(): Observable<void> {
    return this.http.delete<void>('/api/claims/mine', OWN_PAGE).pipe(this.noteClaimChange());
  }

  adminClaims(): Observable<AdminClaim[]> {
    return this.http.get<AdminClaim[]>('/api/admin/claims');
  }

  decideClaim(id: number, action: 'approve' | 'reject'): Observable<void> {
    return this.http
      .post<void>(`/api/admin/claims/${id}`, { action }, OWN_PAGE)
      .pipe(this.noteClaimChange());
  }

  repointClaim(id: number, name: string): Observable<void> {
    return this.http
      .put<void>(`/api/admin/claims/${id}/lifter`, { name }, OWN_PAGE)
      .pipe(this.noteClaimChange());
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

  clubStatus(name: string): Observable<{ owner: boolean; waiting: boolean }> {
    return this.http.get<{ owner: boolean; waiting: boolean }>('/api/club-status', {
      params: new HttpParams().set('name', name),
    });
  }

  askForClub(kind: 'own' | 'new', name: string): Observable<unknown> {
    return this.http.post(`/api/club-requests/${kind}`, { name }, OWN_PAGE);
  }

  myClubs(): Observable<MyClubs> {
    return this.http.get<MyClubs>('/api/my/clubs');
  }

  mergeClubs(keep: string, absorb: string): Observable<unknown> {
    return this.http.post('/api/clubs/merge', { keep, absorb }, OWN_PAGE);
  }

  splitClub(name: string): Observable<unknown> {
    return this.http.post('/api/clubs/split', { name }, OWN_PAGE);
  }

  moveLifter(sex: string, name: string, to: string, movedOn: string): Observable<{ status: string }> {
    const body = { sex, name, to, moved_on: movedOn };
    return this.http.post<{ status: string }>('/api/moves', body, OWN_PAGE);
  }

  decideMove(id: number, action: 'approve' | 'reject'): Observable<unknown> {
    return this.http.post(`/api/moves/${id}`, { action }, OWN_PAGE);
  }

  adminClubs(): Observable<AdminClubs> {
    return this.http.get<AdminClubs>('/api/admin/clubs');
  }

  decideClubRequest(id: number, action: 'approve' | 'reject'): Observable<unknown> {
    return this.http.post(`/api/admin/club-requests/${id}`, { action }, OWN_PAGE);
  }

  removeClubOwner(clubId: number, userId: number): Observable<unknown> {
    return this.http.delete(`/api/admin/clubs/${clubId}/owners/${userId}`, OWN_PAGE);
  }

  athlete(sex: string, name: string): Observable<Lifter[]> {
    return this.http.get<Lifter[]>(
      `/api/athletes/${encodeURIComponent(sex)}/${encodeURIComponent(name)}`,
    );
  }
}
