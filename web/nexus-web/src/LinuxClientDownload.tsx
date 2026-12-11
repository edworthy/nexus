import {useEffect,useState} from 'react';
import {api,type LinuxClientPackageInfo} from './api';

export default function LinuxClientDownload() {
  const [info,setInfo]=useState<LinuxClientPackageInfo|null>(null);
  useEffect(()=>{
    let active=true;
    api.linuxClientDownload().then(value=>{if(active)setInfo(value);}).catch(()=>{});
    return ()=>{active=false;};
  },[]);

  return <section className="linux-client-download" aria-label="Nexus Linux Client download">
    <div className="linux-client-download-copy">
      <strong>Nexus Linux Client {info?`· ${info.version}`:'· unavailable'}</strong>
      <p>Download the GTK app for the Linux computer you want to protect. This package is refreshed with each Nexus server release; installing it does not start a backup.</p>
      {info&&<details>
        <summary>Verify download · SHA-256</summary>
        <code>{info.sha256}</code>
        <a href={info.checksum_url}>Download checksum</a>
      </details>}
      {!info&&<small>The client download is not present in this server package.</small>}
    </div>
    {info&&<a className="btn btn-primary linux-client-download-button" href={info.download_url}>
      Download Linux client (.deb)
    </a>}
  </section>;
}
