import { Component, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { catchError, forkJoin, of, switchMap } from 'rxjs';

import { ApiService, ExternalRecord, Lifter, Meet, MeetSummary } from '../api';
import { athleteLink, kg } from '../format';
import { Loaded, load } from '../load';
import { yearOf } from '../text';
import { queryParamSignals } from '../url-state';

type Kind = 'squat' | 'bench' | 'deadlift' | 'total';

/** A record from the loaded results (lifter + meet slug) or, when set abroad, from OpenPowerlifting. */
interface RecordEntry {
  kg: number;
  lifter: Lifter | null;
  date: string;
  meet: string;
  suspect: boolean;
  ext: ExternalRecord | null;
}

interface Row {
  label: string;
  cells: (RecordEntry | null)[];
}

interface Source {
  summary: MeetSummary;
  lifters: Lifter[];
}

const KINDS: { key: Kind; label: string }[] = [
  { key: 'squat', label: 'Squat' },
  { key: 'bench', label: 'Bench press' },
  { key: 'deadlift', label: 'Deadlift' },
  { key: 'total', label: 'Total' },
];

const DIVISIONS = ['Open', 'SJR', 'JR', 'M1', 'M2', 'M3', 'M4'];

function valueOf(l: Lifter, key: Kind): number | null {
  return key === 'total' ? l.total_kg : l[key].best_kg;
}

function classOrder(label: string): number {
  return parseFloat(label) + (label.endsWith('+') ? 1000 : 0);
}

/**
 * Records are computed from the loaded results, never typed in: add a protocol to the data
 * folder and the table updates. The earliest lifter keeps a record when it is equalled.
 */
@Component({
  selector: 'app-records-page',
  imports: [RouterLink],
  template: `
    <h1>Records</h1>
    <p class="sub">
      Best squat, bench press, deadlift and total in every weight class, taken from all loaded
      results. Nothing is entered by hand.
    </p>
    <div class="filters">
      <label>Sex
        <select [value]="f.sex()" (change)="f.sex.set(val($event))">
          <option value="M">Men</option>
          <option value="F">Women</option>
        </select>
      </label>
      <label>Event
        <select [value]="f.event()" (change)="f.event.set(val($event))">
          <option value="SBD">Full power</option>
          <option value="B">Bench press</option>
        </select>
      </label>
      <label>Equipment
        <select [value]="f.equipment()" (change)="f.equipment.set(val($event))">
          <option value="classic">Classic</option>
          <option value="equipped">Equipped</option>
        </select>
      </label>
      <label>Age group
        <select (change)="f.division.set(val($event))">
          <option value="" [selected]="f.division() === ''">All ages (open records)</option>
          @for (d of divisions; track d) {
            <option [value]="d" [selected]="d === f.division()">{{ d }} only</option>
          }
        </select>
      </label>
      <label>Period
        <select (change)="f.year.set(val($event))">
          <option value="" [selected]="f.year() === ''">All time</option>
          @for (y of years(); track y) {
            <option [value]="y" [selected]="y === f.year()">Set in {{ y }}</option>
          }
        </select>
      </label>
    </div>
    @let s = state();
    @switch (s.status) {
      @case ('loading') { <p class="state">Loading all results…</p> }
      @case ('error') { <p class="state error">{{ s.message }}</p> }
      @case ('ready') {
        @if (rows().length === 0) {
          <p class="state">No records for this selection.</p>
        } @else {
          <div class="wrap"><table>
            <tr>
              <th>Class</th>
              @for (k of kinds(); track k.key) { <th>{{ k.label }}</th> }
            </tr>
            @for (r of rows(); track r.label) {
              <tr>
                <td><strong>{{ r.label }}</strong></td>
                @for (c of r.cells; track $index) {
                  <td>
                    @if (c) {
                      <strong>{{ kg(c.kg) }}</strong>
                      @if (c.ext; as e) {
                        <span class="badge" title="Set at an international meet; from OpenPowerlifting">{{ e.fed }}</span>
                      }
                      @if (c.suspect) {
                        <span class="badge warn" title="This meet has data errors; check the protocol">check</span>
                      }
                      <br />
                      @if (c.ext; as e) {
                        {{ e.lifter }}
                        <span class="muted">·
                          <a [href]="meetUrl(e)" target="_blank" rel="noopener">{{ year(c.date) }}</a></span>
                      } @else if (c.lifter) {
                        <a [routerLink]="link(c.lifter)">{{ c.lifter.name }}</a>
                        <span class="muted">· <a [routerLink]="['/meets', c.meet]">{{ year(c.date) }}</a></span>
                      }
                    } @else { <span class="muted">-</span> }
                  </td>
                }
              </tr>
            }
          </table></div>
          <p class="muted">
            Only ranked lifters count. "check" marks a record from a meet whose spreadsheet has
            validation errors. Weight classes changed over the years, so an old and a new class with
            the same limit are listed together.
          </p>
          @if (hasExternal()) {
            <p class="muted">
              Cells with an EPF or IPF badge are records Bulgarian lifters set abroad, from
              <a [href]="externalSource" target="_blank" rel="noopener">OpenPowerlifting</a>
              (refreshed {{ externalDate() }}); the year links to the meet there. Full power only.
              @if (externalStale()) { Some pages could not be refreshed, so a few values may be older. }
            </p>
          }
        }
      }
    }
  `,
})
export class RecordsPage {
  private readonly api = inject(ApiService);
  /** Bench-press meets have one lift (the total is the bench), so one column. */
  protected readonly kinds = computed(() => (this.f.event() === 'B' ? KINDS.filter((k) => k.key === 'bench') : KINDS));
  protected readonly divisions = DIVISIONS;
  protected readonly externalSource = 'https://www.openpowerlifting.org/records/raw/bulgarianpf';
  protected readonly meetUrl = (r: ExternalRecord) => `https://www.openpowerlifting.org/m/${r.meet}`;
  /** Records set abroad come from a snapshot the API serves; if it fails the section just hides. */
  private readonly external = toSignal(
    this.api.externalRecords().pipe(catchError(() => of(null))),
    { initialValue: null },
  );
  protected readonly externalDate = computed(() => (this.external()?.generated_at ?? '').slice(0, 10));
  protected readonly externalStale = computed(() => (this.external()?.stale_pages ?? 0) > 0);
  protected readonly hasExternal = computed(() =>
    this.rows().some((r) => r.cells.some((c) => c?.ext)));
  protected readonly kg = kg;
  protected readonly link = athleteLink;
  protected readonly year = yearOf;

  protected readonly f = queryParamSignals(inject(ActivatedRoute), inject(Router), {
    sex: 'M', event: 'SBD', equipment: 'classic', division: '', year: '',
  }, { sex: ['M', 'F'], event: ['SBD', 'B'], equipment: ['classic', 'equipped'] });

  protected readonly state = toSignal(
    load(
      this.api.meets().pipe(
        switchMap((list) =>
          list.length === 0
            ? of([] as Source[])
            : forkJoin(
                list.map((m) =>
                  this.api.meet(m.slug).pipe(
                    switchMap((meet: Meet) =>
                      of({ summary: m, lifters: meet.classes.flatMap((c) => c.lifters) }),
                    ),
                  ),
                ),
              ),
        ),
      ),
    ),
    { initialValue: { status: 'loading' } as Loaded<Source[]> },
  );

  private readonly sources = computed(() => {
    const s = this.state();
    return s.status === 'ready' ? s.data : [];
  });

  protected readonly years = computed(() =>
    [...new Set(this.sources().map((s) => yearOf(s.summary.date ?? s.summary.slug)).filter(Boolean))]
      .sort().reverse());

  protected readonly rows = computed<Row[]>(() => {
    const { sex, event, equipment, division, year } = {
      sex: this.f.sex(), event: this.f.event(), equipment: this.f.equipment(),
      division: this.f.division(), year: this.f.year(),
    };
    const best = new Map<string, (RecordEntry | null)[]>();
    const consider = (label: string, i: number, rec: RecordEntry) => {
      const cells = best.get(label) ?? this.kinds().map(() => null);
      const old = cells[i];
      if (!old || rec.kg > old.kg || (rec.kg === old.kg && rec.date < old.date)) cells[i] = rec;
      best.set(label, cells);
    };
    for (const src of this.sources()) {
      const date = src.summary.date ?? src.summary.slug;
      if (year && yearOf(date) !== year) continue;
      for (const l of src.lifters) {
        if (l.status !== 'ranked' || l.sex !== sex || l.equipment !== equipment || l.event !== event) continue;
        if (division && l.division !== division) continue;
        this.kinds().forEach(({ key }, i) => {
          const kgValue = valueOf(l, key);
          if (kgValue === null || kgValue <= 0) return;
          const rec: RecordEntry = {
            kg: kgValue, lifter: l, date, meet: src.summary.slug, suspect: src.summary.errors > 0,
            ext: null,
          };
          consider('All classes', i, rec);
          if (l.weight_class) consider(l.weight_class, i, rec);
        });
      }
    }
    // Records set abroad (EPF/IPF) join the same table; the age division picks which pages apply.
    if (event === 'SBD' && division !== 'Open') {
      for (const sec of this.external()?.sections ?? []) {
        if (sec.sex !== sex || sec.equipment !== equipment || sec.division !== division) continue;
        for (const row of sec.rows) {
          this.kinds().forEach(({ key }, i) => {
            const e = row.records[key];
            if (!e || (year && yearOf(e.date) !== year)) return;
            const rec: RecordEntry = {
              kg: e.kg, lifter: null, date: e.date, meet: e.meet, suspect: false, ext: e,
            };
            consider('All classes', i, rec);
            consider(row.label, i, rec);
          });
        }
      }
    }
    return [...best]
      .map(([label, cells]) => ({ label, cells }))
      .sort((a, b) =>
        a.label === 'All classes' ? -1 : b.label === 'All classes' ? 1
          : classOrder(a.label) - classOrder(b.label));
  });

  protected val(event: Event): string {
    return (event.target as HTMLInputElement | HTMLSelectElement).value;
  }
}
