import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import {
  BacenSnapshot,
  MarketAssumptionImportRequest,
  MarketAssumptionImportResponse,
  Security,
} from '../models';

/** Public Brazilian market-data: assumptions (Bacen) and real securities (Tesouro/B3). */
@Injectable({ providedIn: 'root' })
export class MarketDataService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiBaseUrl}/market-data`;

  importAssumptions(
    req: MarketAssumptionImportRequest,
  ): Observable<MarketAssumptionImportResponse> {
    return this.http.post<MarketAssumptionImportResponse>(`${this.base}/assumptions`, req);
  }

  /** Live SELIC/IPCA and derived nominal curve from Bacen SGS (does not persist). */
  fetchBacenSnapshot(): Observable<BacenSnapshot> {
    return this.http.get<BacenSnapshot>(`${this.base}/bacen-snapshot`);
  }

  /** Live list of tradable Tesouro Direto securities. */
  listTesouro(): Observable<Security[]> {
    return this.http.get<Security[]>(`${this.base}/securities/tesouro`);
  }

  /** Live search of B3 equities (brapi) by ticker or company name. */
  searchB3(search: string): Observable<Security[]> {
    return this.http.get<Security[]>(`${this.base}/securities/b3`, { params: { search } });
  }
}
