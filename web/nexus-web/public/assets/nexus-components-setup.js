(() => {
  "use strict";

  const el = (id) => document.getElementById(id);
  const notice = el("notice");
  const checkButton = el("check-updates");
  const rebootButton = el("reboot-now");
  const planBox = el("update-plan");
  const jobBox = el("job-status");
  const dialog = el("confirm-dialog");
  const form = el("confirm-form");
  const errorBox = el("dialog-error");
  const actionConfig = {
    "system-update-check": {
      title: "Check for system updates", phrase: "CHECK FOR SYSTEM UPDATES",
      description: "Refresh APT indexes. No packages are installed or removed."
    },
    "system-update-review": {
      title: "Review package transaction", phrase: "REVIEW PACKAGE TRANSACTION",
      description: "Simulate only the selected operation. A separate approval is required to apply it."
    },
    "system-update-apply": {
      title: "Apply reviewed transaction", phrase: "APPLY REVIEWED TRANSACTION", backupRequired: true,
      description: "Apply only this reviewed transaction. Changes are rechecked under APT; services may restart. No automatic reboot."
    },
    "system-reboot": {
      title: "Reboot Nexus server", phrase: "REBOOT NEXUS SERVER", backupRequired: true,
      description: "Request a normal reboot only after checking packages and workloads. Recovery is not confirmed until a different boot is observed."
    },
    "urbackup-install": {
      title: "Install UrBackup Server",
      phrase: "INSTALL URBACKUP SERVER",
      description: "Download the pinned UrBackup Server 2.5.38 Debian 13 amd64 package, review its APT dependencies, and install it to the backup folder you select.",
      backupPath: true
    },
    "docker-install": {
      title: "Install Docker Engine",
      phrase: "INSTALL AND ENABLE DOCKER ENGINE",
      description: "Install and start Docker Engine from the configured Debian repositories. Docker may add firewall rules. The Nexus web process is not added to the Docker group."
    },
    "music-install": {
      title: "Install OwnTone music server",
      phrase: "INSTALL OWNTONE MUSIC SERVER",
      description: "Install the optional OwnTone service. Its library and network sharing remain unconfigured until you review those settings."
    },
    "vm-host-install": {
      title: "Install QEMU and libvirt",
      phrase: "INSTALL QEMU AND LIBVIRT",
      description: "Install the fixed QEMU and libvirt package set. Nexus simulates the APT transaction first and refuses removals or upgrades. The libvirt host socket is enabled when installation completes."
    },
    "rdp-install": {
      title: "Install Nexus RDP",
      phrase: "RDP-INSTALL",
      description: "Install the managed remote desktop profile. Network access and a user account are configured as separate owner actions."
    },
    "gnome-rdp-install": {
      title: "Install GNOME Remote Desktop",
      phrase: "GNOME-RDP-INSTALL",
      description: "Install GNOME Remote Desktop from the configured repositories while keeping its system service masked until you configure it."
    },
    "smart-install": {
      title: "Install SMART disk tools",
      phrase: "SMART-INSTALL",
      description: "Install smartmontools without starting the distribution SMART service. Nexus disk sampling remains a separate opt-in action."
    },
    "mergerfs-install": {
      title: "Install MergerFS pooling support",
      phrase: "INSTALL MERGERFS FOR OPTIONAL POOLING",
      description: "Install mergerfs and fuse3 only. This does not create a pool, modify disks or mount filesystems."
    }
  };

  let owner = null;
  let currentAction = null;
  let lastPlan = null;
  let lastMaintenance = null;
  let submitting = false;
  let statusBusy = false;
  let refreshTimer = null;

  async function request(path, options = {}) {
    const headers = { Accept: "application/json", ...(options.headers || {}) };
    if (options.body !== undefined) headers["Content-Type"] = "application/json";
    const response = await fetch(`/api/v1/${path}`, {
      method: options.method || "GET",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      credentials: "same-origin",
      cache: "no-store",
      redirect: "error"
    });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const err = new Error(data && typeof data.error === "string" ? data.error : "service_unavailable");
      err.status = response.status;
      throw err;
    }
    return data;
  }

  function setNotice(message, tone = "") {
    notice.textContent = message;
    notice.dataset.tone = tone;
  }

  function actionPost(action, argumentsObject, phrase, password) {
    return request("admin/setup/action", {
      method: "POST",
      headers: { "X-CSRF-Token": owner.csrf },
      body: { action, arguments: argumentsObject, confirm: phrase, current_password: password }
    });
  }

  function statusText(state, version = null) {
    if (version) return `Installed · ${version}`;
    const labels = {
      active: "Running",
      active_lan: "Running on the private LAN",
      active_loopback: "Running locally",
      running: "Running",
      running_unverified: "Running · review",
      installed: "Installed",
      installed_disabled: "Installed · disabled",
      enabled_stopped: "Enabled · stopped",
      not_installed: "Not installed",
      not_configured: "Not configured",
      partial: "Partial install · review",
      failed: "Service failed · review",
      review_required: "Review required",
      unavailable: "Status unavailable",
      unknown: "Status unavailable",
      inactive: "Installed · inactive",
      disabled: "Installed · disabled",
      service_stopped: "Installed · stopped",
      scanning: "Installed · scanning",
      indexed: "Installed · ready"
    };
    return labels[state] || (state ? String(state).replaceAll("_", " ") : "Status unavailable");
  }

  function setCard(name, state, version, installAvailable) {
    const card = document.querySelector(`[data-component="${name}"]`);
    if (!card) return;
    const pill = card.querySelector("[data-status]");
    const button = card.querySelector(".component-action");
    if (pill) {
      pill.textContent = statusText(state, version);
      pill.dataset.tone = ["installed", "active", "running", "indexed"].includes(state) ? "ready" :
        ["partial", "failed", "review_required", "unavailable", "unknown"].includes(state) ? "warning" : "";
    }
    if (button) {
      const installed = ["installed", "active", "active_lan", "active_loopback", "running", "running_unverified", "installed_disabled", "enabled_stopped", "indexed", "scanning", "service_stopped"].includes(state);
      button.disabled = !owner || !installAvailable || installed || statusBusy;
      button.textContent = installed ? "Already installed" : installAvailable ? button.dataset.defaultLabel : "Unavailable on this server";
    }
  }

  function renderComponents(data) {
    const urbackup = data.urbackup || {};
    setCard("urbackup", urbackup.package_status || "unavailable", urbackup.version,
      urbackup.install_available === true);

    const apps = data.applications || {};
    const docker = apps.engine || {};
    const dockerInstalled = docker.installed === true;
    setCard("docker", dockerInstalled ? (docker.service?.active === "active" ? "active" : "installed_disabled") : "not_installed",
      docker.server_version || docker.cli_version, apps.install_available === true);

    const music = apps.music || {};
    setCard("music", music.state || (music.installed ? "installed" : "unavailable"), music.package_version,
      music.install_available === true);

    const virt = data.virtualisation || {};
    const virtInstalled = virt.qemu?.status === "installed" && virt.libvirt?.status === "installed";
    setCard("virtualisation", virtInstalled ? (virt.libvirt.service_state === "active" ? "active" : "installed_disabled") :
      (virt.qemu?.status === "partial" || virt.libvirt?.status === "partial" ? "partial" : "not_installed"),
      virt.qemu?.version || virt.libvirt?.version,
      virt.install_supported === true && virtInstalled === false &&
        virt.qemu?.status === "not_installed" && virt.libvirt?.status === "not_installed");

    const rdp = data.rdp || {};
    setCard("rdp", rdp.state || "unavailable", null, rdp.state === "not_installed");
    const gnome = data.gnome_rdp || {};
    setCard("gnome-rdp", gnome.state || "unavailable", null,
      gnome.gnome === true && gnome.state === "not_installed");

    const smart = data.smart || {};
    setCard("smart", smart.tools_installed ? "installed" : "not_installed", null,
      smart.tools_installed !== true);
    const mergerfs = data.mergerfs || {};
    setCard("mergerfs", mergerfs.package_status || "unavailable", mergerfs.version,
      mergerfs.install_available === true);
  }

  const labels = {repair: "Dependency repair", upgrade: "Full upgrade", autoremove: "Autoremove"};
  function appendText(parent, tag, text, className = "") {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    parent.append(node);
    return node;
  }
  function maintenanceReady() {
    return Boolean(owner && !statusBusy && !submitting && lastMaintenance &&
      Array.isArray(lastMaintenance.workload_blockers) && lastMaintenance.workload_blockers.length === 0);
  }
  function setMaintenanceButtons() {
    checkButton.disabled = !owner || statusBusy || submitting || !lastMaintenance;
    rebootButton.disabled = !maintenanceReady();
    document.querySelectorAll(".review-action").forEach(button => { button.disabled = checkButton.disabled; });
    planBox.querySelectorAll("button").forEach(button => {
      button.disabled = !maintenanceReady() || !lastPlan || !Array.isArray(lastPlan.blockers) || lastPlan.blockers.length > 0 ||
        !Number.isInteger(lastPlan.expires_epoch) || Date.now() >= lastPlan.expires_epoch * 1000;
    });
  }
  function renderPlan(plan) {
    planBox.replaceChildren();
    lastPlan = plan && plan.source === "nexus_apt_simulation_v2" && plan.data_simulated === false &&
      typeof plan.plan_id === "string" && Array.isArray(plan.rows) && Array.isArray(plan.blockers) && labels[plan.operation] ? plan : null;
    planBox.hidden = !lastPlan;
    if (!lastPlan) return;
    const changes = lastPlan.rows;
    const head = document.createElement("div"); head.className = "plan-heading";
    appendText(head, "h3", labels[plan.operation] + " · review");
    appendText(head, "p", `${changes.filter(r=>r.action === "install").length} install/upgrade · ${changes.filter(r=>r.action === "remove").length} remove · ${changes.filter(r=>r.action === "configure").length} configure`);
    planBox.append(head);
    if (changes.length) {
      const wrap = document.createElement("div"); wrap.className = "maintenance-table-wrap";
      const table = document.createElement("table"); table.className = "maintenance-table";
      table.setAttribute("aria-label", "Reviewed package transaction");
      const header = document.createElement("thead"); const tr = document.createElement("tr");
      ["Package", "Action", "Installed", "Candidate", "Arch"].forEach(value=>appendText(tr,"th",value));
      header.append(tr); table.append(header);
      const body = document.createElement("tbody");
      for (const row of changes) {
        const tr = document.createElement("tr");
        if (row.action === "remove") tr.className = "package-remove";
        [row.package,row.action,row.old || "—",row.new || "—",row.arch || "—"].forEach(value=>appendText(tr,"td",String(value)));
        body.append(tr);
      }
      table.append(body); wrap.append(table); planBox.append(wrap);
    } else appendText(planBox, "p", "No package changes were proposed.", "plan-empty");
    if (plan.blockers.length) {
      const warnings = document.createElement("div"); warnings.className="job-status"; warnings.dataset.tone="warning";
      appendText(warnings,"strong","Blocked transaction");
      const list = document.createElement("ul");
      plan.blockers.forEach(reason=>appendText(list,"li",String(reason))); warnings.append(list); planBox.append(warnings);
    }
    appendText(planBox,"p","Affected services may restart. Package scripts, external workloads and backup/restore integrity are not verified.","muted");
    if (changes.length) {
      const apply = appendText(planBox,"button","Apply reviewed " + labels[plan.operation].toLowerCase(),"button button-primary");
      apply.type="button"; apply.addEventListener("click",()=>openAction("system-update-apply",{plan_id:plan.plan_id}));
    }
    const expiry = Number.isInteger(plan.expires_epoch) ? new Date(plan.expires_epoch*1000).toLocaleTimeString() : "unknown";
    appendText(planBox,"p","One-use approval expires at " + expiry + ". Review again after any transaction.","muted");
    setMaintenanceButtons();
  }
  function renderMaintenance(data) {
    if (!data || data.ok !== true || data.maintenance?.version !== 2) throw new Error("invalid_maintenance_status");
    lastMaintenance = data.maintenance;
    const m = lastMaintenance;
    statusBusy = data.job?.state === "running" || m.state === "running" || m.state === "reboot_pending";
    el("host-name").textContent = data.hostname || "Nexus server";
    el("last-check").textContent = Number.isInteger(m.checked_epoch) ? new Date(m.checked_epoch*1000).toLocaleString() : "Not checked";
    el("reboot-indicator").textContent = m.reboot_required === true ? "Requested by package" : m.reboot_required === false ? "No marker detected" : "Unknown";
    const blockers = el("workload-blockers"); blockers.replaceChildren();
    const known = Array.isArray(m.workload_blockers);
    el("workload-state").textContent = !known ? "Not checked during job" : m.workload_blockers.length ? "Maintenance blocked" : "Known workloads quiesced";
    blockers.hidden = known && m.workload_blockers.length === 0;
    if (!blockers.hidden) {
      appendText(blockers,"strong",known ? "Prepare a maintenance window" : "Workload safety will be rechecked");
      const list = document.createElement("ul");
      if (known) m.workload_blockers.forEach(reason=>appendText(list,"li",String(reason)));
      else appendText(list,"li","No assumption is made about active workloads while another job is running.");
      blockers.append(list);
    }
    jobBox.hidden = false;
    jobBox.dataset.tone = ["failed","interrupted"].includes(m.state) ? "bad" : m.state === "completed" ? "ready" : "";
    jobBox.replaceChildren();
    appendText(jobBox,"strong",`${String(m.state).replaceAll("_"," ")} · ${String(m.stage).replaceAll("_"," ")}`);
    appendText(jobBox,"div",String(m.message || "No verified maintenance result."));
    if (data.job?.state === "running" && !String(data.job.action).startsWith("system-")) appendText(jobBox,"p","Another setup action is running.","muted");
    renderPlan(m.plan);
    setMaintenanceButtons();
    document.querySelectorAll(".component-action").forEach(button=>{ if(statusBusy) button.disabled=true; });
  }
  async function refreshStatus() {
    if (refreshStatus.pending || !owner) return;
    refreshStatus.pending = true;
    try {
      const maintenance = await request("admin/maintenance/status");
      renderMaintenance(maintenance);
      const m = lastMaintenance;
      if (m.state === "reboot_pending") setNotice("Reboot requested; waiting for a new boot identity and service checks.","warning");
      else if (m.state === "failed" || m.state === "interrupted") setNotice("Maintenance requires review. Inspect the local journal before retrying.","warning");
      else if (m.state === "running") setNotice("Maintenance in progress. Closing this page does not cancel it.");
      else setNotice("Signed in as the Nexus owner. Host maintenance and optional installation are separate.","ready");
      // Component observations can be slower than the dedicated maintenance journal.
      // Do not poll them while an APT transaction or reboot is pending.
      if (!statusBusy && (Date.now() - (refreshStatus.componentsAt || 0) > 12000)) {
        refreshStatus.componentsAt = Date.now();
        const data = await request("admin/setup/status");
        if (data.ok !== true) throw new Error("invalid_setup_status");
        renderComponents(data);
      }
    } catch (error) {
      lastMaintenance = null; lastPlan = null; statusBusy = true; setMaintenanceButtons();
      document.querySelectorAll(".component-action").forEach(button=>{button.disabled=true;});
      if (error.status === 401 || error.status === 403) {
        owner = null; setNotice("Sign in to the Nexus console as owner, then return to maintenance.","warning");
      } else setNotice("Server status unavailable. A reboot or disconnect is not proof of success; reconnect to verify.","warning");
    } finally { refreshStatus.pending = false; }
  }

  function addExtraFields(action) {
    const extra = el("extra-fields");
    extra.replaceChildren();
    if (actionConfig[action]?.backupRequired) {
      const label = document.createElement("label"); label.className = "check-field";
      const checkbox = document.createElement("input"); checkbox.type="checkbox";
      checkbox.name="backup_confirmed"; checkbox.required=true;
      const text = document.createElement("span");
      text.textContent="I have independently verified backup and recovery access, drained workloads, and accepted downtime. Nexus does not verify restore success.";
      label.append(checkbox,text); extra.append(label);
    }
    if (action === "urbackup-install") {
      const label = document.createElement("label");
      label.className = "field-label";
      label.htmlFor = "urbackup-path";
      label.textContent = "Empty backup folder on a mounted data volume";
      const input = document.createElement("input");
      input.id = "urbackup-path";
      input.name = "backup_path";
      input.placeholder = "/mnt/backups/urbackup";
      input.autocomplete = "off";
      input.required = true;
      const acknowledgement = document.createElement("label");
      acknowledgement.className = "check-field";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.name = "secure_admin_ack";
      checkbox.required = true;
      const text = document.createElement("span");
      text.textContent = "I will create a separate UrBackup admin account after installation; without one, access to backups may be open to users who can reach the UrBackup web interface.";
      acknowledgement.append(checkbox, text);
      extra.append(label, input, acknowledgement);
    }
  }

  function openAction(action, args = {}) {
    const config = actionConfig[action];
    if (!config || !owner || statusBusy || submitting || !lastMaintenance || (config.backupRequired && !maintenanceReady())) return;
    currentAction = { action, args, config };
    el("dialog-title").textContent = action === "system-update-review" ? "Review " + labels[args.operation] : config.title;
    el("dialog-description").textContent = config.description;
    el("confirmation-phrase").textContent = config.phrase;
    el("typed-confirmation").value = "";
    el("owner-password").value = "";
    errorBox.hidden = true;
    errorBox.textContent = "";
    addExtraFields(action);
    el("submit-action").disabled = false;
    el("submit-action").textContent = "Confirm";
    dialog.showModal();
    if (config.backupPath) el("urbackup-path").focus();
    else el("typed-confirmation").focus();
  }

  function friendlyError(error) {
    if (error.status === 403) return "The owner password or session was not accepted. Sign in again and retry.";
    if (error.status === 409) return "Nexus could not accept this action. Refresh server status and review the package plan before retrying.";
    if (error.status === 401) return "Your owner session has expired. Sign in again, then retry.";
    if (error.message === "update_plan_changed_recheck_required") return "Package changes have changed since the preview. Check for updates again and review the new list.";
    if (error.message === "urbackup_backup_path_must_be_on_mounted_data_volume") return "Choose a folder on a mounted data volume under /mnt, /media or /srv.";
    if (error.message === "urbackup_backup_directory_must_be_empty") return "Choose an empty backup folder.";
    return "Action outcome is unknown. Refresh persistent status before trying again.";
  }

  async function submitAction(event) {
    event.preventDefault();
    if (!currentAction || !owner || statusBusy || submitting || !lastMaintenance) return;
    const phrase = el("typed-confirmation").value;
    const password = el("owner-password").value;
    if (phrase !== currentAction.config.phrase) {
      errorBox.textContent = "The confirmation phrase does not match.";
      errorBox.hidden = false;
      return;
    }
    if (!password) {
      errorBox.textContent = "Enter the current Nexus owner password.";
      errorBox.hidden = false;
      return;
    }
    const args = { ...currentAction.args };
    if (currentAction.config.backupRequired) {
      if (!maintenanceReady() || !form.elements.backup_confirmed?.checked) {
        errorBox.textContent = "Recheck workload safety and confirm the independent backup."; errorBox.hidden=false; return;
      }
      args.backup_confirmed = "true";
    }
    if (currentAction.action === "urbackup-install") {
      args.backup_path = el("urbackup-path").value.trim();
      args.secure_admin_ack = form.elements.secure_admin_ack.checked ? "true" : "false";
      if (!args.backup_path || args.secure_admin_ack !== "true") {
        errorBox.textContent = "Choose the backup folder and acknowledge the UrBackup admin-account requirement.";
        errorBox.hidden = false;
        return;
      }
    }
    const submit = el("submit-action");
    submitting = true; setMaintenanceButtons();
    submit.disabled = true;
    submit.textContent = "Submitting…";
    errorBox.hidden = true;
    try {
      const result = await actionPost(currentAction.action, args, phrase, password);
      if (result.ok !== true) throw Object.assign(new Error("action_refused"), { status: 409 });
      statusBusy = true; refreshStatus.componentsAt = 0;
      dialog.close();
      setNotice("Action accepted, not completed. Review the persistent result.");
      await refreshStatus();
    } catch (error) {
      if (!error.status || error.status >= 500) {
        statusBusy=true; lastMaintenance=null; setMaintenanceButtons();
        void refreshStatus();
      }
      errorBox.textContent = friendlyError(error);
      errorBox.hidden = false;
    } finally {
      submitting = false; setMaintenanceButtons();
      submit.disabled = false;
      submit.textContent = "Confirm";
      el("owner-password").value = "";
      if (currentAction && dialog.open) el("typed-confirmation").focus();
    }
  }

  async function init() {
    document.querySelectorAll(".component-action").forEach((button) => {
      button.dataset.defaultLabel = button.textContent;
      button.addEventListener("click", () => openAction(button.dataset.action));
    });
    form.addEventListener("submit", submitAction);
    el("cancel-action").addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => { currentAction = null; el("owner-password").value=""; el("typed-confirmation").value=""; });
    checkButton.addEventListener("click", () => openAction("system-update-check"));
    document.querySelectorAll(".review-action").forEach(button => button.addEventListener("click", () =>
      openAction("system-update-review", {operation:button.dataset.operation})));
    rebootButton.addEventListener("click", () => openAction("system-reboot"));
    try {
      owner = await request("auth/me");
      if (owner.role !== "owner") {
        setNotice("Only the Nexus owner can install components or run server maintenance. Sign in with the owner account.", "warning");
        return;
      }
      await refreshStatus();
      refreshTimer = window.setInterval(refreshStatus, 3500);
    } catch {
      setNotice("Sign in to the Nexus console as the owner, then return to this page.", "warning");
    }
  }

  init();
})();
