import {Component,ChangeDetectionStrategy,inject,provideZonelessChangeDetection} from '@angular/core';
import {bootstrapApplication} from '@angular/platform-browser';
import {provideStore,Store} from '@ngxs/store';
import {AppState,Toggle} from './state';
import {snapshot} from './model';

@Component({selector:'app-watch',changeDetection:ChangeDetectionStrategy.OnPush,
  template:"<span>{{light()?'ダークに変更':'ライトに変更'}}</span>"})
class Watch { light=inject(Store).selectSignal(AppState.light); }

@Component({selector:'app-root',changeDetection:ChangeDetectionStrategy.OnPush,imports:[Watch],
  template:`<nav>CONTROLS</nav>
    <aside>@for(i of watchers; track i){<app-watch/>}</aside>
    <ul>@for(r of rows; track r.id){<li><strong>{{r.id}}</strong><span>{{r.title}}</span><input/></li>}</ul>`})
class Board {
  store=inject(Store);
  label='開始';
  size=0;
  watchers:number[]=[];
  rows=snapshot(0,0);
  setup(n:number){this.size=n;this.apply(0)}
  apply(op:number){this.rows=snapshot(this.size,op)}
  watch(n:number){this.watchers=Array.from({length:n},(_,i)=>i)}
  change(){this.label=this.label==='開始'?'完了':'開始'}
  toggle(){this.store.dispatch(new Toggle())}
}
bootstrapApplication(Board,{providers:[provideZonelessChangeDetection(),provideStore([AppState])]});
