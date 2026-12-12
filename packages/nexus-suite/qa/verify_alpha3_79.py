#!/usr/bin/env python3
"""Read-only archive coordination gate for the proposed alpha3-79 release."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

def command(*args):return subprocess.check_output(args,text=True).strip()
def check(condition,message):
    if not condition:raise ValueError(message)

def main():
    package=Path(sys.argv[1]).resolve(strict=True)
    check(command('dpkg-deb','-f',str(package),'Package')=='nexus-suite','wrong Suite package')
    check(command('dpkg-deb','-f',str(package),'Version')=='0.1.0~alpha3-79','wrong Suite version')
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory);subprocess.run(['dpkg-deb','-x',str(package),directory],check=True)
        versions=json.loads((root/'usr/share/doc/nexus-suite/component-versions.json').read_text())
        check(versions.get('nexus-auth')=='0.1.0-47' and versions.get('nexus-web')=='0.1.0-61','Auth/Web release drift')
        downloads=root/'usr/share/nexus-auth/downloads';client=downloads/'nexus-linux-client.deb'
        check((downloads/'nexus-linux-client.version').read_text().strip()=='0.1.0-12','bundled client stamp drift')
        check(command('dpkg-deb','-f',str(client),'Version')=='0.1.0-12','inner client version drift')
        check(command('dpkg-deb','-f',str(client),'Package')=='nexus-linux-client','wrong client package')
        digest=hashlib.sha256(client.read_bytes()).hexdigest()
        check((downloads/'nexus-linux-client.deb.sha256').read_text()==f'{digest}  nexus-linux-client_0.1.0-12_all.deb\n','bundled client checksum mismatch')
        files={'usr/bin/nexus-maintenance':'packages/nexus-suite/assets/nexus-maintenance',
               'usr/lib/nexus-suite/nexus_setup_broker.py':'packages/nexus-suite/assets/nexus_setup_broker.py',
               'usr/lib/nexus-auth/nexus_auth.py':'services/nexus-auth/src/nexus_auth.py',
               'usr/share/nexus-web/components-setup.html':'web/nexus-web/public/components-setup.html',
               'usr/share/nexus-web/assets/nexus-components-setup.js':'web/nexus-web/public/assets/nexus-components-setup.js',
               'usr/share/nexus-web/assets/nexus-components-setup.css':'web/nexus-web/public/assets/nexus-components-setup.css'}
        checkout=Path(__file__).resolve().parents[3]
        for installed,source in files.items():
            check((root/installed).read_bytes()==(checkout/source).read_bytes(),'archive/source drift: '+installed)
        check(bool((root/'usr/bin/nexus-maintenance').stat().st_mode&0o111),'maintenance helper not executable')
    print('Alpha3-79 archive/embedded client/source gate passed; not runtime acceptance.')
if __name__=='__main__':main()
