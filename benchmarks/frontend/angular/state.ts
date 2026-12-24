import { Injectable, inject } from '@angular/core';
import { Action, Selector, State, StateContext, Store } from '@ngxs/store';
import data from '../data.json';

interface Model {
  query: string;
  light: boolean;
  selected: number;
  profile: { model: { name: string; city: string; enabled: boolean } };
}

export class SetQuery {
  static readonly type = '[City] Search';
  constructor(readonly value: string) {}
}
export class SelectExample {
  static readonly type = '[Examples] Select';
  constructor(readonly id: number) {}
}
export class Toggle { static readonly type = '[Appearance] Toggle'; }

@State<Model>({
  name: 'app',
  defaults: {query: '', light: false, selected: 1, profile: {model: {name: '', city: '', enabled: false}}}
})
@Injectable()
export class AppState {
  @Action(SetQuery)
  search(ctx: StateContext<Model>, action: SetQuery) { ctx.patchState({query: action.value}); }
  @Action(SelectExample)
  select(ctx: StateContext<Model>, action: SelectExample) { ctx.patchState({selected: action.id}); }
  @Action(Toggle)
  toggle(ctx: StateContext<Model>) { ctx.patchState({light: !ctx.getState().light}); }
  @Selector() static keyword(s: Model) { return s.query; }
  @Selector() static cities(s: Model) { return data.cities.filter(c => c.includes(s.query)); }
  @Selector() static current(s: Model) { return s.selected; }
  @Selector() static light(s: Model) { return s.light; }
}

@Injectable({providedIn: 'root'})
export class Facade {
  private store = inject(Store);
  query = this.store.selectSignal(AppState.keyword);
  cities = this.store.selectSignal(AppState.cities);
  light = this.store.selectSignal(AppState.light);
  current = this.store.selectSignal(AppState.current);
  deliveries = this.store.select(AppState.current);
  nextOwner = 0;
  search(q: string) { this.store.dispatch(new SetQuery(q)); }
  toggle() { this.store.dispatch(new Toggle()); }
  select(id: number) { this.store.dispatch(new SelectExample(id)); }
}
