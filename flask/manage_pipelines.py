#!/usr/bin/env python3
"""
Unified Data Pipeline Management Script

This script provides a centralized way to manage and run all data update processes
across the Model.earth data pipeline ecosystem.

Usage:
    python manage_pipelines.py list                    # List all available pipelines
    python manage_pipelines.py info <node_id>          # Show details for a specific node
    python manage_pipelines.py run <node_id>           # Run a specific pipeline node
    python manage_pipelines.py status                  # Show status of all pipelines
    python manage_pipelines.py dependencies <node_id>  # Show dependencies for a node
    python manage_pipelines.py chain <node_id>         # Run a node, then its child nodes (parent_node)
    python manage_pipelines.py run <node_id> -- <args> # Pass extra arguments to the node's command

Add --json to list, info or chain for output that CLI agents can parse.
Run and chain exit non-zero when a step fails, so an agent can stop there.
"""

import csv
import json
import os
import sys
import shlex
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

# Get the script directory
SCRIPT_DIR = Path(__file__).parent
NODES_CSV = SCRIPT_DIR.parent / "nodes.csv"
NODES_JSON = SCRIPT_DIR.parent / "nodes.json"
# nodes.csv links start at the webroot (e.g. data-pipeline/industries/naics).
WEBROOT = SCRIPT_DIR.parent.parent


def node_work_path(node: Dict) -> Path:
    return (WEBROOT / node.get('link', '')).resolve()


def resolve_command(command: str, work_path) -> str:
    """Run .py commands with a Python interpreter.

    Uses the node folder's own env/ when it has one, so each node keeps its
    pinned packages; otherwise the interpreter running this script.
    """
    parts = shlex.split(command)
    if not parts:
        return command
    local = Path(work_path) / "env" / "bin" / "python"
    python = str(local) if local.exists() else sys.executable
    if parts[0].endswith('.py'):
        parts = [python] + parts
    elif parts[0] in ('python', 'python3'):
        parts[0] = python
    return shlex.join(parts)


def child_nodes(node_id: str, nodes: Optional[List[Dict]] = None) -> List[Dict]:
    """Nodes whose parent_node is node_id, in run order."""
    nodes = nodes if nodes is not None else load_nodes_csv()
    kids = [n for n in nodes if (n.get('parent_node') or '').strip() == node_id]
    return sorted(kids, key=lambda n: int(n.get('order') or 0))


def chain_ids(node_id: str, nodes: Optional[List[Dict]] = None) -> List[str]:
    """node_id followed by its descendants, depth first."""
    nodes = nodes if nodes is not None else load_nodes_csv()
    ids, seen = [], set()

    def walk(nid):
        if nid in seen:
            return
        seen.add(nid)
        ids.append(nid)
        for kid in child_nodes(nid, nodes):
            walk(kid['node_id'])

    walk(node_id)
    return ids


def load_nodes_csv() -> List[Dict]:
    """Load nodes from CSV file."""
    nodes = []
    if not NODES_CSV.exists():
        print(f"Warning: {NODES_CSV} not found")
        return nodes
    
    with open(NODES_CSV, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        nodes = list(reader)
    return nodes


def load_nodes_json() -> Dict:
    """Load nodes from JSON file."""
    if not NODES_JSON.exists():
        print(f"Warning: {NODES_JSON} not found")
        return {}
    
    with open(NODES_JSON, 'r', encoding='utf-8') as f:
        return json.load(f)


def list_all_pipelines(as_json: bool = False):
    """List all available pipeline nodes."""
    nodes = load_nodes_csv()
    if as_json:
        keys = ('node_id', 'name', 'description', 'type', 'link', 'python_cmds', 'processing_time_est', 'parent_node', 'run_process_available')
        print(json.dumps([{k: n.get(k, '') for k in keys} for n in nodes], indent=1))
        return
    
    print("\n" + "="*80)
    print("MODEL.EARTH DATA PIPELINE NODES")
    print("="*80 + "\n")
    
    # Group by type
    by_type = {}
    for node in nodes:
        node_type = node.get('type', 'unknown')
        if node_type not in by_type:
            by_type[node_type] = []
        by_type[node_type].append(node)
    
    for node_type in sorted(by_type.keys()):
        print(f"\n{node_type.upper().replace('_', ' ')}:")
        print("-" * 80)
        for node in sorted(by_type[node_type], key=lambda x: int(x.get('order', 0))):
            node_id = node.get('node_id', 'N/A')
            name = node.get('name', 'N/A')
            description = node.get('description', '')[:60]
            processing_time = node.get('processing_time_est', 'unknown')
            print(f"  [{node_id:10s}] {name:40s} ({processing_time:10s})")
            if description:
                print(f"            {description}")
    
    print(f"\n\nTotal: {len(nodes)} pipeline nodes")
    print("="*80 + "\n")


def show_node_info(node_id: str, as_json: bool = False):
    """Show detailed information for a specific node."""
    nodes = load_nodes_csv()
    
    node = next((n for n in nodes if n.get('node_id') == node_id), None)
    if not node:
        print(f"Error: Node '{node_id}' not found")
        sys.exit(1)
    if as_json:
        info = dict(node)
        info['work_path'] = str(node_work_path(node))
        info['resolved_command'] = resolve_command(node.get('python_cmds', ''), node_work_path(node))
        info['chain'] = chain_ids(node_id, nodes)
        print(json.dumps(info, indent=1))
        return
    
    print("\n" + "="*80)
    print(f"NODE INFORMATION: {node_id}")
    print("="*80 + "\n")
    
    print(f"Name:        {node.get('name', 'N/A')}")
    print(f"Type:        {node.get('type', 'N/A')}")
    print(f"Description: {node.get('description', 'N/A')}")
    print(f"\nCommand:")
    print(f"  {node.get('python_cmds', 'N/A')}")
    print(f"\nWorking Directory:")
    print(f"  {node.get('link', 'N/A')}")
    print(f"\nOutput Path:")
    print(f"  {node.get('output_path', 'N/A')}")
    print(f"\nOutput Info:")
    print(f"  {node.get('output_info', 'N/A')}")
    print(f"\nProcessing Time: {node.get('processing_time_est', 'unknown')}")
    print(f"Folder Size:     {node.get('folder_size', 'unknown')}")
    print(f"Rate Limited:    {node.get('rate_limited', 'unknown')}")
    print(f"Parallel Safe:   {node.get('n8n_parallel_safe', 'unknown')}")
    
    deps = node.get('dependencies', '')
    if deps:
        print(f"\nDependencies:")
        for dep in deps.split(','):
            print(f"  - {dep.strip()}")
    
    api_keys = node.get('api_keys_required', 'none')
    if api_keys and api_keys.lower() != 'none':
        print(f"\nAPI Keys Required:")
        for key in api_keys.split(','):
            print(f"  - {key.strip()}")
    
    data_source = node.get('data_sources', '')
    if data_source:
        print(f"\nData Source: {data_source}")
    
    print("\n" + "="*80 + "\n")


def show_dependencies(node_id: str):
    """Show dependency chain for a node."""
    nodes_json = load_nodes_json()
    nodes_csv = load_nodes_csv()
    
    # Find node in CSV for name
    node_csv = next((n for n in nodes_csv if n.get('node_id') == node_id), None)
    if not node_csv:
        print(f"Error: Node '{node_id}' not found")
        return
    
    node_name = node_csv.get('name', node_id)
    
    # Find connections in JSON
    connections = nodes_json.get('connections', {})
    
    print("\n" + "="*80)
    print(f"DEPENDENCY CHAIN: {node_name} ({node_id})")
    print("="*80 + "\n")
    
    # Find what leads to this node
    upstream = []
    for source_node, targets in connections.items():
        for target_list in targets.get('main', []):
            for target in target_list:
                if target.get('node') == node_name:
                    upstream.append(source_node)
    
    if upstream:
        print("Upstream Dependencies (runs before this node):")
        for dep in upstream:
            print(f"  → {dep}")
    else:
        print("No upstream dependencies (can run independently)")
    
    # Find what this node leads to
    downstream = connections.get(node_name, {}).get('main', [])
    if downstream:
        print("\nDownstream Dependencies (runs after this node):")
        for target_list in downstream:
            for target in target_list:
                print(f"  → {target.get('node', 'N/A')}")
    else:
        print("\nNo downstream dependencies (terminal node)")
    
    print("\n" + "="*80 + "\n")


def run_node(node_id: str, dry_run: bool = False, extra_args: Optional[List[str]] = None) -> int:
    """Run a specific pipeline node. Returns the exit code."""
    nodes = load_nodes_csv()
    
    node = next((n for n in nodes if n.get('node_id') == node_id), None)
    if not node:
        print(f"Error: Node '{node_id}' not found")
        return 1
    
    command = node.get('python_cmds', '')
    
    if not command:
        print(f"Error: No command specified for node '{node_id}'")
        return 1
    
    work_path = node_work_path(node)
    if extra_args:
        command = f"{command} {shlex.join(extra_args)}"
    command = resolve_command(command, work_path)
    
    if not work_path.exists():
        print(f"Error: Working directory does not exist: {work_path}")
        return 1
    
    print("\n" + "="*80)
    print(f"RUNNING NODE: {node.get('name', node_id)} ({node_id})")
    print("="*80 + "\n")
    print(f"Command:     {command}")
    print(f"Directory:   {work_path}")
    print(f"Processing:  {node.get('processing_time_est', 'unknown')}")
    
    if dry_run:
        print("\n[DRY RUN] Would execute command above")
        return 0
    
    print("\nStarting execution...\n", flush=True)
    
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=str(work_path),
            check=False
        )
        
        if result.returncode == 0:
            print(f"\n✓ Node '{node_id}' completed successfully")
        else:
            print(f"\n✗ Node '{node_id}' exited with code {result.returncode}")
        return result.returncode
            
    except Exception as e:
        print(f"\n✗ Error running node '{node_id}': {e}")
        return 1


def run_chain(node_id: str, dry_run: bool = False, as_json: bool = False) -> int:
    """Run node_id and then each child node; stop at the first failure."""
    ids = chain_ids(node_id)
    if len(ids) == 1 and not any(n.get('node_id') == node_id for n in load_nodes_csv()):
        print(f"Error: Node '{node_id}' not found")
        return 1
    print(f"Chain: {' -> '.join(ids)}")
    steps = []
    code = 0
    for nid in ids:
        started = datetime.now().isoformat(timespec='seconds')
        code = run_node(nid, dry_run=dry_run)
        steps.append({'node_id': nid, 'returncode': code, 'started_at': started})
        if code != 0:
            print(f"Chain stopped at '{nid}'.")
            break
    if as_json:
        print(json.dumps({'chain': ids, 'steps': steps, 'success': code == 0}, indent=1))
    return code


def show_status():
    """Show status of all pipelines."""
    nodes = load_nodes_csv()
    
    print("\n" + "="*80)
    print("PIPELINE STATUS OVERVIEW")
    print("="*80 + "\n")
    
    # Count by type
    by_type = {}
    by_time = {'fast': 0, 'medium': 0, 'slow': 0, 'very_slow': 0}
    rate_limited = 0
    parallel_safe = 0
    
    for node in nodes:
        node_type = node.get('type', 'unknown')
        by_type[node_type] = by_type.get(node_type, 0) + 1
        
        time_est = node.get('processing_time_est', '').lower()
        if time_est in by_time:
            by_time[time_est] += 1
        
        if node.get('rate_limited', '').lower() == 'yes':
            rate_limited += 1
        
        if node.get('n8n_parallel_safe', '').lower() == 'yes':
            parallel_safe += 1
    
    print("Pipeline Distribution by Type:")
    for node_type in sorted(by_type.keys()):
        print(f"  {node_type:20s}: {by_type[node_type]:3d} nodes")
    
    print(f"\nProcessing Time Distribution:")
    for time_cat in ['fast', 'medium', 'slow', 'very_slow']:
        print(f"  {time_cat:10s}: {by_time[time_cat]:3d} nodes")
    
    print(f"\nOther Statistics:")
    print(f"  Rate Limited:     {rate_limited}/{len(nodes)} nodes")
    print(f"  Parallel Safe:   {parallel_safe}/{len(nodes)} nodes")
    print(f"  Total Nodes:      {len(nodes)}")
    
    print("\n" + "="*80 + "\n")


def main():
    """Main entry point."""
    argv = sys.argv[1:]
    extra_args = []
    if '--' in argv:
        cut = argv.index('--')
        argv, extra_args = argv[:cut], argv[cut + 1:]
    as_json = '--json' in argv
    dry_run = '--dry-run' in argv
    argv = [a for a in argv if a not in ('--json', '--dry-run')]
    if not argv:
        print(__doc__)
        sys.exit(1)
    
    command = argv[0].lower()
    node_id = argv[1] if len(argv) > 1 else None
    
    if command == 'list':
        list_all_pipelines(as_json)
    
    elif command == 'status':
        show_status()
    
    elif command in ('info', 'run', 'chain', 'dependencies'):
        if not node_id:
            print(f"Usage: python manage_pipelines.py {command} <node_id>")
            sys.exit(1)
        if command == 'info':
            show_node_info(node_id, as_json)
        elif command == 'run':
            sys.exit(run_node(node_id, dry_run=dry_run, extra_args=extra_args))
        elif command == 'chain':
            sys.exit(run_chain(node_id, dry_run=dry_run, as_json=as_json))
        else:
            show_dependencies(node_id)
    
    else:
        print(f"Unknown command: {command}")
        print(__doc__)
        sys.exit(1)


if __name__ == '__main__':
    main()

