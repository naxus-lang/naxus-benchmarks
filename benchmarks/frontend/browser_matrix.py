"""Run the separate large-list checks first, then the trusted input probes."""
import sys
from browser_regression import main,BASE
from browser_gate import summarize
from browser_trusted import main as trusted

if __name__=='__main__':
    assert __debug__
    for name in sys.argv[1:]:
        core=BASE/name
        report=summarize(core)
        assert not report['issues'] and report['mode']=='core'
        browser=report['browser']
        large=main(browser,'large')
        extra=summarize(large)
        assert not extra['issues'] and extra['manifest']==report['manifest']
        if browser!='safari':
            trusted(core,False)
            if browser=='chrome':trusted(core,True)
