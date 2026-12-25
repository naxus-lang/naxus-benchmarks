"""The transition fixture owns search and form values for one screen lifetime."""
from startup import prepare,FRAMEWORKS
from startup_vite import EXT
from build import replace


def fixture(d,a,t):
    prepare(d,a,t)
    if a!='A04':
        return
    if t=='naxus':
        # The startup example's root Store retains an edited form across visits.
        profile=d/'features/profile'
        (profile/'profile-scope.nx').write_text('class ProfileScope {}\n')
        scope="import { ProfileScope } from './profile-scope.nx';\n"
        replace(profile/'profile-component.nx','@Component({',scope+'@Component({\n  scope: ProfileScope,')
        replace(profile/'profile-state.nx','@State()',scope+
                "import { Scoped } from '@naxus/di/scoped';\n@State()\n@Scoped(ProfileScope)")
    if t=='angular':
        replace(d/'angular/profile.ts','ngxsForm="app.profile"',
                'ngxsForm="app.profile" [ngxsFormClearOnDestroy]="true"')
    if t not in FRAMEWORKS:
        return
    f=d/('Home.'+EXT[t])
    reset="set('name','');set('city','');set('enabled',false);set('note','初期値');set('saved','');"
    if t in ('solid','react'):
        replace(f,"()=>set('home',true)","()=>{if(!s.home){"+reset+"set('home',true)}}")
        replace(f,"()=>set('home',false)","()=>{if(s.home){set('query','');set('home',false)}}")
    elif t=='svelte':
        replace(f,"()=>s.home=true","()=>{if(!s.home){"+reset+"s.home=true}}")
        replace(f,"()=>s.home=false","()=>{if(s.home){set('query','');s.home=false}}")
    else:
        replace(f,'@click="s.home=true"','@click="list"')
        replace(f,'@click="s.home=false"','@click="edit"')
        replace(f,'</script>',"function list(){if(!s.home){"+reset.replace('set(','s.set(')+
                "s.home=true}}\nfunction edit(){if(s.home){s.query='';s.home=false}}\n</script>")
