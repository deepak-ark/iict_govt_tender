import { Component, ElementRef, OnDestroy, OnInit, ViewChild } from '@angular/core';
import { WizardAutosaveService } from '../../../core/services/wizard-autosave.service';
import { NavigationCancel, NavigationEnd, NavigationError, NavigationStart, Router, RouterOutlet } from '@angular/router';
import { Subscription } from 'rxjs';
import { WizardBannerComponent } from '../wizard-banner/wizard-banner.component';
import { WizardNavComponent } from '../wizard-nav/wizard-nav.component';

/** The frame around every student-form step: the banner and the step list stay put while only the form beside
 * them changes - so moving between steps never rebuilds the page, collapses its height or jumps the scroll. */
@Component({
  selector: 'app-wizard-shell',
  standalone: true,
  imports: [RouterOutlet, WizardBannerComponent, WizardNavComponent],
  template: `
    <div class="wizard-shell" style="padding:0 15px;">
      <app-wizard-banner></app-wizard-banner>
      <div class="workspace">
        <app-wizard-nav></app-wizard-nav>
        <div class="form-column" #formColumn><router-outlet></router-outlet></div>
      </div>
    </div>
  `,
})
export class WizardShellComponent implements OnInit, OnDestroy {
  @ViewChild('formColumn', { static: true }) formColumn!: ElementRef<HTMLElement>;
  private sub?: Subscription;
  private releaseTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(private tabs: WizardAutosaveService, private router: Router) {}

  ngOnInit(): void {
    this.tabs.refreshLock();
    // While the next step loads its data it is briefly shorter than the step it replaces, which would shorten the page
    // and throw the scroll position back up. So the form area keeps the previous height until the new step has settled.
    this.sub = this.router.events.subscribe((e) => {
      if (e instanceof NavigationStart) this.hold();
      else if (e instanceof NavigationEnd || e instanceof NavigationCancel || e instanceof NavigationError) this.release();
    });
  }

  private hold(): void {
    if (this.releaseTimer) clearTimeout(this.releaseTimer);
    this.releaseTimer = null;
    const el = this.formColumn.nativeElement;
    el.style.minHeight = `${el.offsetHeight}px`;
  }

  private release(): void {
    if (this.releaseTimer) clearTimeout(this.releaseTimer);
    this.releaseTimer = setTimeout(() => (this.formColumn.nativeElement.style.minHeight = ''), 700);
  }

  ngOnDestroy(): void {
    this.sub?.unsubscribe();
    if (this.releaseTimer) clearTimeout(this.releaseTimer);
  }
}
