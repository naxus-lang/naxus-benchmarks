import { ChangeDetectionStrategy, Component, computed, inject, Injector, afterNextRender, signal, provideZonelessChangeDetection } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { provideStore } from '@ngxs/store';
import { NgxsFormDirective, withNgxsFormPlugin } from '@ngxs/form-plugin';
import { AppState, Facade } from './state';
import data from '../data.json';

const page = document.querySelector('app-root')!.getAttribute('data-page');

@Component({
  selector: 'city-search', changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<main id="search">
    <label>都市名 <input #q [value]="app.query()" (input)="app.search(q.value)"></label>
    <p>検索語「{{app.query()}}」</p><p>検索結果 {{app.cities().length}} 件</p>
    @if (app.cities().length) {
      <ul>@for (city of app.cities(); track city) { <li>{{city}}</li> }</ul>
    } @else { <p>該当する都市はありません。</p> }
    <button (click)="app.search('')">検索条件をクリア</button>
  </main>`
})
class City { app = inject(Facade); }

@Component({
  selector: 'profile-form', imports: [ReactiveFormsModule, NgxsFormDirective],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<main id="profile">
    <form [formGroup]="form" ngxsForm="app.profile" [ngxsFormDebounce]="-1" (ngSubmit)="save()">
      <label>氏名 <input formControlName="name" required maxlength="50"></label>
      <label>都道府県 <select formControlName="city" required>
        <option value="">選択してください</option><option value="13">東京都</option><option value="27">大阪府</option>
      </select></label>
      <label><input type="checkbox" formControlName="enabled">有効</label>
      @if (form.invalid) {<p>氏名を2〜50文字で入力し、都道府県を選択してください。</p>}
      <button type="submit" [disabled]="form.invalid">保存</button>
      <button type="button" (click)="form.reset()">リセット</button>
      <button type="button" (click)="load()">読み込み</button>
    </form>
    <p>保存済み {{saved}}</p><label>メモ <textarea [formControl]="note"></textarea></label>
  </main>`
})
class Profile {
  builder = inject(FormBuilder).nonNullable;
  note = this.builder.control('初期値');
  form = this.builder.group({
    name: this.builder.control('', [Validators.required, c => {
      const n = [...c.value].length;
      return n >= 2 && n <= 50 ? null : {length: true};
    }]),
    city: ['', Validators.required], enabled: false
  });
  saved = '';
  save() {
    if (this.form.invalid) return;
    const value = this.form.getRawValue();
    this.saved = value.name;
    console.log(value.city);
    if (value.enabled) console.log('enabled');
  }
  load() { this.form.setValue({name: '東京', city: '13', enabled: true}); }
}

@Component({
  selector: 'article-home', changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<label>検索語 <input type="search" #q [value]="query()" (input)="search(q.value)"></label>
    <button (click)="query.set('')">クリア</button>
    <p role="status">検索結果 {{rows().length}} 件</p>
    <ul>@for (row of rows(); track row[0]) {
      <li><strong>{{row[0]}}</strong><span>{{row[1]}}</span><input aria-label="行メモ"></li>
    }</ul>
    <div class="choices">
      <button [disabled]="selected()===1" (click)="app.select(1)">基本構文</button>
      <button [disabled]="selected()===2" (click)="app.select(2)">クラス</button>
    </div>`
})
class Home {
  app = inject(Facade);
  private injector = inject(Injector);
  search(value: string) {
    const field = document.activeElement;
    if (field instanceof HTMLInputElement && field.closest('li')) {
      const {selectionStart, selectionEnd, selectionDirection} = field;
      afterNextRender(() => {
        if (!field.isConnected || document.activeElement !== document.body) return;
        field.focus({preventScroll: true});
        field.setSelectionRange(selectionStart, selectionEnd, selectionDirection ?? 'none');
      }, {injector: this.injector});
    }
    this.query.set(value);
  }
  query = signal('');
  selected = signal(0);
  rows = computed(() => {
    const words = this.query().toLowerCase().split(/\s+/).filter(Boolean);
    const rank = (row: string[]) => Number(row[0].toLowerCase().includes(words[0] ?? ''));
    return data.articles.filter(row => words.every(w => row.some(s => s.toLowerCase().includes(w))))
      .sort((a,b) => rank(b) - rank(a));
  });
  constructor() {
    const owner = ++this.app.nextOwner;
    this.app.deliveries.pipe(takeUntilDestroyed()).subscribe(id => {
      if (page === 'lifetime') console.log(1000 + owner * 10 + id);
      this.selected.set(id);
    });
  }
}

@Component({
  selector: 'site-host', imports: [Home], changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div [attr.data-theme]="app.light() ? 'light' : 'dark'">
    <header><nav><button (click)="home.set(true)">ホーム</button><button (click)="home.set(false)">紹介</button></nav>
      <button (click)="app.toggle()">{{app.light() ? 'ダークに変更' : 'ライトに変更'}}</button>
      @if (probe) {
        <button id="advance" (click)="app.select(3-app.current())">次へ</button>
        <span id="witness">{{app.current()}}</span>
      }
    </header>
    @if (home()) { <article-home/> } @else { <h1>このサンプルについて</h1> }
  </div>`
})
class Host {
  app = inject(Facade);
  home = signal(true);
  probe = page === 'lifetime';
}

@Component({
  selector: 'app-root', imports: [City, Profile, Host], changeDetection: ChangeDetectionStrategy.OnPush,
  template: `@switch (page) {
    @case ('store') { <city-search/> }
    @case ('forms') { <profile-form/> }
    @default { <site-host id="app"/> @if (page === 'hosts') { <site-host id="other"/> } }
  }`
})
class App { page = page; }

bootstrapApplication(App, {providers: [provideZonelessChangeDetection(), provideStore([AppState], withNgxsFormPlugin())]});
