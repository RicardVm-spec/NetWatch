# NetWatch
A desktop tool for monitoring and managing Cisco network equipment via a browser—similar in nature to Zabbix or DNA Center, but much smaller—that runs on a single PC and comes packaged as an .exe file, requiring no additional installations.

# Features
+ **SNMP Monitoring**: interface status, inbound and outbound traffic (with graphs), uptime, and IP addresses for each port.
+ **Alerts** threshold- and duration-based rules. Alerts open and close automatically and can also be dismissed. They only trigger for ports that were previously active and then went down—not for ports that never had a cable connected.
+ **Automatic Topology** an interactive map discovered via CDP, showing ports for each link and highlighting devices that are not yet being monitored.
+ **In-browser CLI** a full SSH terminal (xterm.js) accessible within the Topology tab. It prompts for a username and password for each session; these credentials are not saved.
+ **PDF Reports** includes a list of devices, the percentage of interfaces that are "up/up," and the network topology as it appeared at the time the report was generated.
+ **Convenience Features** available in Spanish and English, with light and dark mode options, plus a button to shut down the tool.

# Security
It is intended for personal use on a single PC: it listens only on localhost, rejects requests from other sources, verifies and pins the SSH fingerprint of each device, does not expose SNMP communities, and maintains an audit log of actions. It does not yet include a login mechanism or HTTPS, as it is not designed to be exposed to the network.

