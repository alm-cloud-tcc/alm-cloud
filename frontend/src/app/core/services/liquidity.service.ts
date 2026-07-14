import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import { LiquidityLadder, LiquidityPersistedQuery } from '../models';

/** Liquidity ladder: asset inflows vs. liability outflows per period. */
@Injectable({ providedIn: 'root' })
export class LiquidityService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiBaseUrl}/liquidity`;

  /** liquidity ladder resolved from persisted IDs. */
  persistedLadder(query: LiquidityPersistedQuery): Observable<LiquidityLadder> {
    return this.http.post<LiquidityLadder>(`${this.base}/ladder/persisted`, query);
  }
}
