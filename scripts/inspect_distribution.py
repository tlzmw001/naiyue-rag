"""Audit exact wheel/sdist members before considering any publication."""
from email.parser import Parser
import hashlib
import argparse
from packaging.version import Version
import json
from pathlib import Path,PurePosixPath
import sys
import tarfile
import zipfile

HISTORICAL={'a2_snapshot.py','bootstrap.py','chroma_store.py','retrieval.py','tracing.py'}
RESOURCES={'naiyue_rag/resources/config.yaml','naiyue_rag/resources/models.json'}
AGENT_RESOURCES={'naiyue_rag/agent/knowledge.md','naiyue_rag/agent/skills/testing-knowledge/SKILL.md'}
MONITOR_RESOURCES={'naiyue_rag/monitor/assets/'+name for name in ('index.html','monitor.css','monitor.js')}
MCP_MODULES={'naiyue_rag/agent/host.py','naiyue_rag/agent/mcp.py'}
GIT_SYNC_MODULES={'naiyue_rag/core/git_sync_settings.py','naiyue_rag/ingestion/git_source.py',
                  'naiyue_rag/serving/git_sync.py','naiyue_rag/serving/git_sync_host.py',
                  'naiyue_rag/storage/git_sync_store.py'}
TRACE_MODULES={'naiyue_rag/trace/__main__.py','naiyue_rag/trace/writer.py',
               'naiyue_rag/storage/trace_store.py','naiyue_rag/storage/trace_schema.py'}


def audit(path,expected_version=None):
    if path.suffix=='.whl':
        with zipfile.ZipFile(path) as archive:
            names=set(archive.namelist())
            info=[n for n in names if n.endswith('.dist-info/METADATA')];assert len(info)==1
            metadata=Parser().parsestr(archive.read(info[0]).decode())
            version=metadata['Version']
            assert metadata['Name']=='naiyue-rag' and version and str(Version(version))==version
            if expected_version is not None:assert version==expected_version
            assert len(metadata.get_all('Requires-Dist'))>=25
            entry=[n for n in names if n.endswith('.dist-info/entry_points.txt')]
            assert len(entry)==1 and 'nyr = naiyue_rag.cli:main' in archive.read(entry[0]).decode()
            assert RESOURCES<=names
            requires_agent=any(dep.split('==')[0]=='langchain' for dep in metadata.get_all('Requires-Dist'))
            if requires_agent or 'naiyue_rag/agent/runtime.py' in names:
                assert AGENT_RESOURCES|TRACE_MODULES|{'naiyue_rag/agent/runtime.py'}<=names
            if 'mcp==2.3.0' in metadata.get_all('Requires-Dist') or 'naiyue_rag/agent/mcp.py' in names:
                assert MCP_MODULES<=names
                assert {'mcp==2.3.0','mcp-types==2.3.0'}<=set(metadata.get_all('Requires-Dist'))
            for name in names:
                p=PurePosixPath(name)
                assert '..' not in p.parts and not p.is_absolute() and '\\' not in name and ':' not in name
                assert name.startswith('naiyue_rag/') or '.dist-info/' in name
                if name.startswith('naiyue_rag/'):
                    assert name.endswith('.py') or name in RESOURCES or name in AGENT_RESOURCES or name in MONITOR_RESOURCES,name
                    assert not (p.parent==PurePosixPath('naiyue_rag') and p.name in HISTORICAL),name
            assert 'naiyue_rag/__main__.py' in names and 'naiyue_rag/cli.py' in names
    else:
        with tarfile.open(path,'r:gz') as archive:
            members=archive.getmembers();assert not any(m.issym() or m.islnk() for m in members)
            assert all(not PurePosixPath(m.name).is_absolute() and '..' not in PurePosixPath(m.name).parts and '\\' not in m.name for m in members)
            names={str(PurePosixPath(m.name).relative_to(PurePosixPath(m.name).parts[0])) for m in members if m.isfile()}
            assert RESOURCES<=names
            if 'naiyue_rag/agent/runtime.py' in names:
                assert AGENT_RESOURCES|TRACE_MODULES<=names
            if 'naiyue_rag/agent/mcp.py' in names:
                assert MCP_MODULES<=names
            assert {'pyproject.toml','packaging_support.py','README.md'}<=names
            for name in names:
                p=PurePosixPath(name)
                assert '..' not in p.parts and not p.is_absolute() and '\\' not in name and ':' not in name
                assert p.parts[0] not in {'tests','experiments','data','research','examples','scripts','docs','.github'}
                assert not p.name.startswith('.env')
                assert not (p.parent==PurePosixPath('naiyue_rag') and p.name in HISTORICAL),name
    if 'naiyue_rag/monitor/app.py' in names:
        assert MONITOR_RESOURCES | {'naiyue_rag/monitor/history.py','naiyue_rag/monitor/runtime.py'} <= names
    if GIT_SYNC_MODULES & names:
        assert GIT_SYNC_MODULES <= names
    return {'version':version if path.suffix=='.whl' else expected_version,'artifact':path.name,'files':len(names),'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-version');parser.add_argument('archives',nargs='+',type=Path)
    args=parser.parse_args()
    for path in args.archives:print(json.dumps(audit(path,args.expected_version),ensure_ascii=False))
