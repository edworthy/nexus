import {useEffect,useState} from 'react';
import {api,type LinuxClientPackageInfo} from './api';

export default function LinuxClientDownload() {
  const [info,setInfo]=useState<LinuxClientPackageInfo|null>(null);
  const [copied,setCopied]=useState<string|null>(null);
  useEffect(()=>{
    let active=true;
    api.linuxClientDownload().then(value=>{if(active)setInfo(value);}).catch(()=>{});
    return ()=>{active=false;};
  },[]);

  async function copy(value:string,field:string) {
    try{await navigator.clipboard.writeText(value);setCopied(field);}
    catch{setCopied(null);}
  }

  return <section className="linux-client-download" aria-label="Nexus Linux Client download">
    <div className="linux-client-download-copy">
      <strong>Nexus Linux Client {info?`· ${info.version}`:'· unavailable'}</strong>
      <p>Download the GTK app for the Linux computer you want to protect. This package is refreshed with each Nexus server release; the client can check this server and install verified updates after local administrator approval.</p>
      {info&&<details>
        <summary>Verify download · SHA-256</summary>
        <code>{info.sha256}</code>
        <a href={info.checksum_url}>Download checksum</a>
      </details>}
      {info?.nexus_url&&info.tls_fingerprint?<details>
        <summary>Set up trusted updates in Nexus Linux Client</summary>
        <p>In the client, open <strong>3 · Companion</strong>, enter these values under <strong>Update Nexus Linux Client from this server</strong>, confirm the fingerprint, then choose <strong>Trust this server for updates</strong>.</p>
        <div className="content-stack">
          <div><small>Nexus HTTPS address (must be reachable from the client)</small><br/><code>{info.nexus_url}</code>{' '}<button type="button" className="text-action" onClick={()=>void copy(info.nexus_url!,'address')}>{copied==='address'?'Copied':'Copy'}</button></div>
          <div><small>TLS certificate SHA-256 fingerprint</small><br/><code>{info.tls_fingerprint}</code>{' '}<button type="button" className="text-action" onClick={()=>void copy(info.tls_fingerprint!,'fingerprint')}>{copied==='fingerprint'?'Copied':'Copy'}</button></div>
        </div>
      </details>:info&&<small>Open the console through direct private HTTPS on the server LAN or VPN to view the update address and certificate fingerprint. Cloudflare Access does not provide a client update pin.</small>}
      {!info&&<small>The client download is not present in this server package.</small>}
    </div>
    {info&&<a className="btn btn-primary linux-client-download-button" href={info.download_url}>
      Download Linux client (.deb)
    </a>}
  </section>;
}
