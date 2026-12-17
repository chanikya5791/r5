#!/usr/bin/env python3
"""Run a disposable ShopLite stack locally; no Docker or external services by default."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import urllib.request
from uuid import uuid4

HERE = Path(__file__).resolve().parent
IDS = ('r6', 'r3', 'r2', 'r4', 'r9', 'r1', 'r8')
DEFAULT_BASE = 48100


def require_ports_free(ports):
    for port in ports.values():
        with socket.socket() as listener:
            try:
                listener.bind(('127.0.0.1', port))
            except OSError as error:
                raise ValueError(f'Port {port} is already in use. Pick a different --base-port.') from error


def wait_ready(child, entry, port, env, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise RuntimeError(f'Process exited {child.returncode} before readiness')
        try:
            if entry.get('probe'):
                probe = subprocess.run(entry['probe'], cwd=entry['path'], env=env, timeout=5,
                                       capture_output=True)
                if probe.returncode != 0:
                    raise OSError('readiness command did not succeed')
            elif entry.get('health'):
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                    f"http://127.0.0.1:{port}{entry['health']}", timeout=1
                ) as response:
                    if response.status != 200:
                        raise OSError(f'HTTP {response.status}')
                    if entry.get('bodyIncludes') and entry['bodyIncludes'].encode() not in response.read(32768):
                        raise OSError('Unexpected health response body')
            else:
                raise ValueError('Each service needs an explicit protocol-ready check')
            return
        except (OSError, subprocess.TimeoutExpired):
            time.sleep(.3)
    raise RuntimeError(f'Readiness timed out after {timeout}s')


def stop_owned(children):
    for child in reversed(children):
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 4
    for child in reversed(children):
        try:
            child.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            pass
    for child in reversed(children):
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()


def start_kafka(run, port, children, timeout):
    config = run / 'kafka.properties'
    controller = port + 1
    config.write_text(f"""process.roles=broker,controller
node.id=1
controller.quorum.bootstrap.servers=127.0.0.1:{controller}
listeners=PLAINTEXT://127.0.0.1:{port},CONTROLLER://127.0.0.1:{controller}
advertised.listeners=PLAINTEXT://127.0.0.1:{port},CONTROLLER://127.0.0.1:{controller}
controller.listener.names=CONTROLLER
listener.security.protocol.map=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
inter.broker.listener.name=PLAINTEXT
log.dirs={run / 'kafka-data'}
num.partitions=1
offsets.topic.replication.factor=1
transaction.state.log.replication.factor=1
transaction.state.log.min.isr=1
auto.create.topics.enable=true
""")
    env = {k: os.environ[k] for k in ('PATH', 'JAVA_HOME', 'HOME', 'TMPDIR') if k in os.environ}
    env['LOG_DIR'] = str(run)
    with (run / 'kafka.log').open('w') as log:
        cluster = subprocess.check_output(['kafka-storage', 'random-uuid'], env=env, text=True, timeout=15).strip()
        try:
            subprocess.run(['kafka-storage', 'format', '--standalone', '-t', cluster, '-c', str(config)],
                           env=env, stdout=log, stderr=subprocess.STDOUT, timeout=20, check=True)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise RuntimeError(f'Kafka storage setup failed: {error}') from error
        child = subprocess.Popen(['kafka-server-start', str(config)], env=env, stdout=log,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        children.append(child)
    wait_ready(child, {'probe': ['kafka-broker-api-versions', '--bootstrap-server', f'127.0.0.1:{port}'],
                      'path': run}, port, env, timeout)
    for topic in ('order.created', 'order.cancelled'):
        try:
            subprocess.run(['kafka-topics', '--bootstrap-server', f'127.0.0.1:{port}', '--create',
                            '--if-not-exists', '--topic', topic, '--partitions', '1', '--replication-factor', '1'],
                           env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15, check=True)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise RuntimeError(f'Failed to create fixture topic {topic}: {error}') from error
    print(f'PASS isolated Kafka on 127.0.0.1:{port}', flush=True)

def stop_signal(_signum, _frame):
    raise KeyboardInterrupt()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workspace', type=Path, help='directory with sibling fixture repositories r1 … r17')
    p.add_argument('--services', type=Path, default=HERE / 'services.json')
    p.add_argument('--base-port', type=int, default=DEFAULT_BASE)
    p.add_argument('--fixture-kafka-port', type=int, help='use an existing, fresh disposable loopback Kafka broker instead of starting one')
    p.add_argument('--kafka-port', type=int, default=48120, help='port for this run’s owned Kafka broker (controller uses next port)')
    p.add_argument('--timeout', type=float, default=25)
    p.add_argument('--check', action='store_true', help='start, probe, and stop; otherwise serve until Ctrl+C')
    p.add_argument('--keep-state', action='store_true', help='retain fresh run directory for log inspection')
    args = p.parse_args()
    signal.signal(signal.SIGTERM, stop_signal)
    workspace = args.workspace.resolve()
    entries = json.loads(args.services.read_text())
    ports = {repo: args.base_port + int(repo[1:]) for repo in IDS}
    if not 1024 <= min(ports.values()) <= max(ports.values()) < 65536:
        p.error('Invalid --base-port')
    kafka_port = args.fixture_kafka_port or args.kafka_port
    if kafka_port in ports.values() or kafka_port in (9092, 29092) or not 1024 <= kafka_port < 65535 or (not args.fixture_kafka_port and kafka_port + 1 in ports.values()):
        p.error('Use an isolated loopback Kafka listener on a separate, non-default port.')
    try:
        for repo in IDS:
            entry = entries[repo]
            entry['path'] = workspace / repo
            if not entry['path'].is_dir() or not entry.get('command'):
                raise ValueError(f'{repo}: missing checkout or startup command')
            for executable in (entry['command'][0], *(entry['probe'][:1] if entry.get('probe') else [])):
                if not shutil.which(executable):
                    raise ValueError(f'{repo}: prerequisite missing: {executable}')
        require_ports_free(ports)
        if args.fixture_kafka_port:
            with socket.create_connection(('127.0.0.1', kafka_port), timeout=2):
                pass
        else:
            require_ports_free({'broker': kafka_port, 'controller': kafka_port + 1})
            for executable in ('kafka-storage', 'kafka-server-start', 'kafka-broker-api-versions', 'kafka-topics'):
                if not shutil.which(executable):
                    raise ValueError(f'Kafka prerequisite missing: {executable}')
    except (OSError, ValueError, KeyError) as error:
        p.exit(2, str(error) + '\n')
    run = Path(tempfile.mkdtemp(prefix='shoplite-r5-'))
    env_shared = {
        'HOST': '127.0.0.1', 'JWT_SECRET': 'shoplite-local-fixture-signing-key-not-for-production',
        'WORKER_KEY': 'shoplite-local-fixture-worker',
        'KAFKA_BROKERS': f'127.0.0.1:{kafka_port}',
        'KAFKA_GROUP_ID': f'shoplite-local-{uuid4().hex}',
        **{f'{repo.upper()}_URL': f'http://127.0.0.1:{port}' for repo, port in ports.items()},
    }
    print(f'Disposable run: {run}', flush=True)
    children = []
    failed = False
    kafka_port = args.fixture_kafka_port or args.kafka_port
    if kafka_port in ports.values() or kafka_port in (9092, 29092) or not 1024 <= kafka_port < 65535 or (not args.fixture_kafka_port and kafka_port + 1 in ports.values()):
        p.error('Use an isolated loopback Kafka listener on a separate, non-default port.')
    repo = 'Kafka'
    try:
        if not args.fixture_kafka_port:
            start_kafka(run, kafka_port, children, args.timeout)
        for repo in IDS:
            entry = entries[repo]
            state = run / repo
            state.mkdir()
            env = {
                **{key: os.environ[key] for key in ('PATH', 'JAVA_HOME', 'GOROOT', 'HOME', 'TMPDIR', 'VIRTUAL_ENV') if key in os.environ},
                **env_shared, 'PORT': str(ports[repo]), 'STATE_DIR': str(state),
            }
            env.update({k: str(v).format_map(env) for k, v in entry.get('env', {}).items()})
            for name, rel_path in entry.get('snapshotFiles', {}).items():
                artifact = entry['path'] / rel_path
                before = artifact.stat()
                dst = state / artifact.name
                shutil.copyfile(artifact, dst)
                after = artifact.stat()
                if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                    raise RuntimeError(f'Artifact changed while preparing {artifact.name}; retry after the build finishes')
                env[name] = str(dst)
                with dst.open('rb') as binary:
                    print(f'{repo} {dst.name} sha256={hashlib.file_digest(binary, "sha256").hexdigest()}', flush=True)
            command = [str(value).format_map(env) for value in entry['command']]
            probe = {**entry, 'probe': [str(value).format_map(env) for value in entry.get('probe', [])]}
            with (state / 'service.log').open('w') as log:
                child = subprocess.Popen(command, cwd=entry['path'], env=env, stdout=log,
                                         stderr=subprocess.STDOUT, start_new_session=True)
                children.append(child)
            wait_ready(child, probe, ports[repo], env, args.timeout)
            print(f'PASS {repo} on 127.0.0.1:{ports[repo]}', flush=True)
        print('PASS stack readiness (not a functional or graph test)', flush=True)
        if not args.check:
            while all(child.poll() is None for child in children):
                time.sleep(.5)
            raise RuntimeError('A service exited while the stack was running')
    except KeyboardInterrupt:
        failed = len(children) < len(IDS) + (not args.fixture_kafka_port)
        print('Interrupted; stopping fixture processes.', flush=True)
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        failed = True
        print(f'FAIL {repo}: {error}', flush=True)
    finally:
        stop_owned(children)
        if not (args.keep_state or failed):
            shutil.rmtree(run)
        else:
            print(f'Fixture state and logs retained at {run}', flush=True)
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
