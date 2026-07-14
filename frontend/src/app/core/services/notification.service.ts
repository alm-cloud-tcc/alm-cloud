import { inject, Injectable } from '@angular/core';
import { MatSnackBar } from '@angular/material/snack-bar';

/** Thin wrapper over `MatSnackBar` for consistent, top-right toasts. */
@Injectable({ providedIn: 'root' })
export class NotificationService {
  private readonly snack = inject(MatSnackBar);

  success(message: string): void {
    this.open(message, 'snack-success');
  }

  error(message: string): void {
    this.open(message, 'snack-error');
  }

  info(message: string): void {
    this.open(message, 'snack-info');
  }

  private open(message: string, panelClass: string): void {
    this.snack.open(message, 'Fechar', {
      duration: 5000,
      panelClass,
      horizontalPosition: 'right',
      verticalPosition: 'top',
    });
  }
}
