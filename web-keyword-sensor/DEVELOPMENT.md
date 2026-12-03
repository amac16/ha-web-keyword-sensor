# Local Home Assistant development instance

## Recommended: Home Assistant OS in Hyper-V

This project is a Supervisor add-on, so use Home Assistant OS (HAOS), not a
Home Assistant Core container, when testing installation and add-on lifecycle.
The Windows development machine has a local Hyper-V VM named
`HA-KeywordSensor-Test`, using the official HAOS 18.3 Hyper-V image (Generation
2, 2 vCPUs, 4 GB RAM).

Open the onboarding UI from the Windows host at <http://172.31.136.25/> and use
the restore flow to upload a production backup. The VM's address is assigned by
Hyper-V's Default Switch and can change; get its current address with:

```powershell
(Get-VMNetworkAdapter -VMName 'HA-KeywordSensor-Test').IPAddresses
```

The VM is attached to Hyper-V's NATed Default Switch, not an External switch.
Per-VM Hyper-V ACLs deny private/local address ranges, multicast, and all IPv6;
they allow stateful outbound TCP 80/443 and UDP 123, plus DHCP and DNS to the
virtual switch gateway. New inbound connections are denied except for the
Windows host's web access to ports 80 and 8123, plus SMB on TCP 445 from the
host's Hyper-V address (`172.31.128.1`) only. This allows web checks and AI
provider APIs while blocking access to LAN devices. Do not replace the switch
with an External switch or remove the VM's ACLs.

## Developing the Web Keyword Sensor app

The current Home Assistant UI calls add-ons **apps**. To iterate on this app
from the Windows checkout:

1. The official **Samba share** app is running, and the local checkout has been
   copied to `W:\web_keyword_sensor` (the `local_apps` share). From Windows,
   open `\\172.31.136.25\local_apps`; use the VM's current IP if it changes.
   Hyper-V permits SMB only from the host, not from the physical LAN.
2. In Home Assistant, check the app store for updates and install **Web Keyword
   Sensor** under **Local apps**. For each code/image change, bump `version` in
   `config.yaml`, copy the changed `config.yaml`, `Dockerfile`, and/or `rootfs`
   files to `W:\web_keyword_sensor`, then check for updates and update/rebuild
   the app. For options-only changes, save the app configuration and restart it.
3. Configure MQTT to use a broker inside this VM (for example, the local
   Mosquitto app and its VM-local hostname/credentials), and make sure the HA
   MQTT integration uses that same broker with discovery enabled. Do not point
   the app at a production LAN broker.

For an initial check, configure one check for `https://example.com` with the
phrase `Example Domain`, `entity_type` set to `binary_sensor`, and an interval
of a few minutes. The app fetches the configured page and publishes MQTT
discovery/state; it does not itself call AI providers.

**Cloud safety:** the LAN ACL does not prevent internet-facing cloud integrations
from controlling cloud-connected devices. Before testing a restored production
backup, disable its automations and cloud control integrations or remove their
production credentials. Use test API keys where possible.

The VM files and restored backup are under
`%USERPROFILE%\Documents\HA-KeywordSensor-Test`; keep backups out of Git.
Use Hyper-V Manager or `VMConnect.exe` to open the VM console. To stop/start it:

```powershell
Stop-VM -Name 'HA-KeywordSensor-Test'
Start-VM -Name 'HA-KeywordSensor-Test'
```

## Local code checks

From the app directory, run the standard-library unit tests and Python syntax
check before copying changes to Home Assistant:

```powershell
python -m unittest discover -s tests
python -m py_compile rootfs/usr/bin/web_ui.py rootfs/usr/bin/web-keyword-sensor
```

## Optional: Home Assistant Core in Docker

`compose.yaml` remains as an optional Core-only setup. It is stopped on this
machine and is not suitable for installing this Supervisor add-on; it also has
no internet access. Use the Hyper-V HAOS VM above for add-on testing.
