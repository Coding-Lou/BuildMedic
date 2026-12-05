# Jenkins SSH build agent: .NET SDK, PowerShell, p4 CLI and the triage venv.
FROM mcr.microsoft.com/dotnet/sdk:10.0.404-noble@sha256:cf3f65c82e25016f002204a1940137934f5a368b4fa7084b6b744b08a4832eff AS dotnet

FROM jenkins/ssh-agent:9.9.0-jdk21@sha256:ce3547ce41f6b4913b604fb0afec0212333524cc5c31c26daca7816f3858058a

ARG P4_BASE_URL
ARG P4_SHA256

# apt packages are not version-pinned (Debian drops old versions from its mirrors).
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl libicu76 zip python3 python3-venv \
 && rm -rf /var/lib/apt/lists/*

COPY --from=dotnet /usr/share/dotnet /usr/share/dotnet
COPY --from=dotnet /usr/share/powershell /usr/share/powershell
# Symlinks (not PATH) so non-interactive SSH sessions find the tools.
RUN ln -s /usr/share/dotnet/dotnet /usr/bin/dotnet \
 && ln -s /usr/share/powershell/pwsh /usr/bin/pwsh

RUN curl -fsSL -o /usr/local/bin/p4 "$P4_BASE_URL/p4" \
 && echo "$P4_SHA256  /usr/local/bin/p4" | sha256sum -c - \
 && chmod 755 /usr/local/bin/p4

COPY requirements.txt /opt/triage-requirements.txt
RUN python3 -m venv /opt/triage-venv \
 && /opt/triage-venv/bin/pip install --no-cache-dir -r /opt/triage-requirements.txt

# setup-sshd copies env vars containing "_" into SSH sessions.
ENV DOTNET_ROOT=/usr/share/dotnet \
    DOTNET_CLI_TELEMETRY_OPTOUT=1 \
    DOTNET_NOLOGO=true

# Pre-create so the named volumes are owned by jenkins.
RUN install -d -o jenkins -g jenkins /home/jenkins/agent /home/jenkins/.nuget
