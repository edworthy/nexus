/** Linux file-backup setup is informational: no shell execution or client install. */
export default function LinuxClientSetup() {
  return <div className="content-stack" aria-label="Linux UrBackup client setup">
    <p className="small-muted">
      This first Linux workflow is for <strong>file backups</strong> of a
      disposable test directory, not Linux disk imaging or bare-metal recovery.
      Nexus does not remotely install a client, configure disks, or run commands
      on the Linux machine.
    </p>
    <ol>
      <li>On the Linux computer, obtain the official <a
        href="https://www.urbackup.org/download.html" target="_blank"
        rel="noopener noreferrer">UrBackup Linux client</a> for your architecture.
        Review the publisher and installer before executing it locally. Do not
        install it from unreviewed piped shell commands.</li>
      <li>During setup, choose a compatible snapshot strategy for your
        filesystem (such as Btrfs or LVM when available). Without filesystem
        snapshots, actively changing files and databases might not form
        a consistent backup; begin with a static disposable test directory.</li>
      <li>Create a disposable test directory on that Linux computer and add
        only that directory to the client's file-backup set. The CLI syntax
        can vary by client release, so inspect its built-in help before applying
        a backup-path change:</li>
    </ol>
    <pre><code>{`urbackupclientctl status
urbackupclientctl add-backupdir --help
sudo urbackupclientctl add-backupdir --path /home/YOUR_USER/NexusBackupTest
urbackupclientctl list-backupdirs`}</code></pre>
    <p className="small-muted">Replace <code>YOUR_USER</code> with the account
      on the Linux computer and create a disposable test file in that
      directory first. Do not point a first test at <code>/</code>,
      your entire home directory, databases or live virtual machine disks.
      These commands are examples for the Linux client terminal, not
      commands that Nexus runs. Adding a directory may require
      <code>sudo</code> because the UrBackup change-password file is
      protected; read-only status and folder listing may not. If the
      directory is already listed, don't add it again.</p>
    <ol start={4}>
      <li>Check Linux client connectivity with <code>urbackupclientctl status</code>.
        A client reporting <code>servers: []</code> has not discovered
        its backup server. If the machines are on different subnets or VLANs,
        use the server's own Status page → Add new client → Discover via
        IP/hostname hint, and verify the local firewall permits discovery.
        On a trusted local network, UrBackup can discover the client. For a
        client outside the LAN, enrol it using UrBackup's own approved
        Internet-client setup rather than opening the server API publicly.</li>
      <li>Read the authenticated client status in Nexus, select the
        Linux machine explicitly, and request a full <em>file</em> backup
        using the confirmed action below (or UrBackup's own interface).
        A request being accepted does not prove that the backup finished.</li>
      <li>Inspect the provider's file history, warnings and progress. Restore
        the disposable file using UrBackup's own recovery tools to a
        <strong> different location</strong>, and compare it with the original
        using the browser's local SHA-256 comparison. Do not overwrite
        the original test file.</li>
    </ol>
    <p className="small-muted">Linux support in this build is operator-selected:
      UrBackup's filtered status response does not attest to the client's
      operating system. No snapshot capability, configured backup path,
      server repository or independent file restoration is verified by Nexus.</p>
  </div>;
}
