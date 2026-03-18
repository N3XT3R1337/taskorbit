<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=6,11,20&height=200&section=header&text=TaskOrbit&fontSize=80&fontColor=ffffff&animation=fadeIn&fontAlignY=35&desc=Distributed%20Task%20Scheduler&descSize=20&descAlignY=55&descColor=ffffff" width="100%" />
</p>

<p align="center">
  <img src="https://readme-typing-svg.herokuapp.com?font=Fira+Code&weight=600&size=22&pause=1000&color=6C63FF&center=true&vCenter=true&multiline=true&repeat=true&width=700&height=100&lines=Distributed+Task+Scheduling+at+Scale;DAG+Dependencies+%7C+Priority+Queues+%7C+Rate+Limiting;Real-time+Monitoring+Dashboard+%7C+Canvas+Workflows;Built+for+Reliability+%E2%80%94+Retries%2C+Heartbeats%2C+Recovery" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white" alt="TypeScript" />
  <img src="https://img.shields.io/badge/Vue.js-4FC08D?style=for-the-badge&logo=vuedotjs&logoColor=white" alt="Vue.js" />
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white" alt="Redis" />
  <img src="https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="License" />
  <img src="https://img.shields.io/badge/tests-248%20passing-brightgreen?style=flat-square" alt="Tests" />
  <img src="https://img.shields.io/badge/coverage-94%25-brightgreen?style=flat-square" alt="Coverage" />
  <img src="https://img.shields.io/badge/version-1.0.0-blue?style=flat-square" alt="Version" />
</p>

<br />

<table align="center">
  <tr>
    <td align="center"><h3>14,500+</h3><p>Lines of Code</p></td>
    <td align="center"><h3>248</h3><p>Tests Passing</p></td>
    <td align="center"><h3>12</h3><p>Core Modules</p></td>
    <td align="center"><h3>Real-time</h3><p>Dashboard</p></td>
  </tr>
</table>

<br />

<h2>Table of Contents</h2>

<p>
  <a href="#features">Features</a>&nbsp;&nbsp;&bull;&nbsp;&nbsp;
  <a href="#architecture">Architecture</a>&nbsp;&nbsp;&bull;&nbsp;&nbsp;
  <a href="#quick-start">Quick Start</a>&nbsp;&nbsp;&bull;&nbsp;&nbsp;
  <a href="#project-structure">Project Structure</a>&nbsp;&nbsp;&bull;&nbsp;&nbsp;
  <a href="#tech-stack">Tech Stack</a>&nbsp;&nbsp;&bull;&nbsp;&nbsp;
  <a href="#api-reference">API Reference</a>&nbsp;&nbsp;&bull;&nbsp;&nbsp;
  <a href="#dashboard">Dashboard</a>&nbsp;&nbsp;&bull;&nbsp;&nbsp;
  <a href="#usage">Usage</a>&nbsp;&nbsp;&bull;&nbsp;&nbsp;
  <a href="#license">License</a>
</p>

<br />

<h2 id="features">Features</h2>

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>Task Decorator API</h3>
      <p>Define tasks with a simple <code>@task</code> decorator. Automatic serialization, routing, and execution with zero boilerplate. Supports synchronous and asynchronous callables.</p>
    </td>
    <td width="50%" valign="top">
      <h3>DAG Dependencies</h3>
      <p>Model complex workflows as directed acyclic graphs. Tasks execute in topological order with automatic dependency resolution and cycle detection.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Priority Queues</h3>
      <p>Multi-level priority queue with configurable levels. High-priority tasks preempt lower ones. Fair scheduling prevents starvation of background work.</p>
    </td>
    <td width="50%" valign="top">
      <h3>Pluggable Broker (Redis + Memory)</h3>
      <p>Swap between Redis for production and an in-memory broker for testing. Clean broker abstraction makes adding new backends straightforward.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Prefork Worker Pool</h3>
      <p>Process-based worker pool with configurable concurrency. Prefork model isolates task execution, preventing memory leaks from affecting the main process.</p>
    </td>
    <td width="50%" valign="top">
      <h3>Cron Scheduling</h3>
      <p>Full cron expression support for periodic tasks. Schedule tasks with standard crontab syntax including intervals, ranges, and day-of-week patterns.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Retry with Exponential Backoff</h3>
      <p>Automatic retry on failure with configurable max attempts and exponential backoff with jitter. Per-task retry policies keep transient failures from cascading.</p>
    </td>
    <td width="50%" valign="top">
      <h3>Token Bucket Rate Limiting</h3>
      <p>Per-task and global rate limiting using the token bucket algorithm. Prevents resource exhaustion and respects external API rate limits gracefully.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Dead Worker Detection</h3>
      <p>Heartbeat-based health monitoring with configurable intervals. Automatically detects crashed workers and re-queues their in-flight tasks for reprocessing.</p>
    </td>
    <td width="50%" valign="top">
      <h3>Result Backend with TTL</h3>
      <p>Store task results with configurable time-to-live. Query results by task ID, with automatic cleanup of expired entries to keep storage lean.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Canvas Workflows (chain/group/chord)</h3>
      <p>Compose tasks into complex workflows. <strong>Chain</strong> pipes output forward, <strong>group</strong> fans out in parallel, and <strong>chord</strong> synchronizes with a callback on completion.</p>
    </td>
    <td width="50%" valign="top">
      <h3>FastAPI Monitoring + Vue Dashboard</h3>
      <p>Real-time monitoring API built on FastAPI with WebSocket support. Vue.js dashboard visualizes worker status, task throughput, queue depth, and failure rates.</p>
    </td>
  </tr>
</table>

<br />

<h2 id="architecture">Architecture</h2>

<details>
<summary><strong>View System Architecture Diagram</strong></summary>
<br />

```mermaid
graph TB
    subgraph Client
        A[Application Code] -->|@task decorator| B[Task API]
        B -->|serialize & route| C[Message]
    end

    subgraph Broker
        C -->|enqueue| D{Pluggable Broker}
        D -->|production| E[Redis Broker]
        D -->|testing| F[Memory Broker]
    end

    subgraph Scheduling
        G[Cron Scheduler] -->|periodic tasks| D
        H[Delayed Scheduler] -->|delayed tasks| D
    end

    subgraph Worker Pool
        E -->|dequeue| I[Consumer]
        I -->|distribute| J[Prefork Pool]
        J --> K1[Worker 1]
        J --> K2[Worker 2]
        J --> K3[Worker N]
    end

    subgraph Task Execution
        K1 -->|execute| L[Task Runner]
        K2 -->|execute| L
        K3 -->|execute| L
        L -->|rate limit| M[Token Bucket]
        L -->|on failure| N[Retry Handler]
        N -->|exponential backoff| D
        L -->|DAG resolution| O[DAG Engine]
        L -->|canvas workflows| P[Chain / Group / Chord]
    end

    subgraph Result Backend
        L -->|store result| Q[Result Store]
        Q -->|TTL expiry| R[(Redis / Memory)]
    end

    subgraph Monitoring
        S[Heartbeat Monitor] -->|health checks| J
        S -->|dead worker detection| D
        T[Metrics Collector] -->|aggregate| U[FastAPI API]
        U -->|WebSocket| V[Vue Dashboard]
    end

    style A fill:#6C63FF,stroke:#333,color:#fff
    style D fill:#FF6B6B,stroke:#333,color:#fff
    style J fill:#4ECDC4,stroke:#333,color:#fff
    style L fill:#FFE66D,stroke:#333,color:#000
    style Q fill:#95E1D3,stroke:#333,color:#000
    style V fill:#F38181,stroke:#333,color:#fff
```

</details>

<br />

<h2 id="quick-start">Quick Start</h2>

```bash
pip install -r requirements.txt
```

```bash
redis-server
```

```bash
python -m taskorbit worker --concurrency 4
```

<br />

<h2 id="usage">Usage</h2>

```python
from taskorbit import task, chain, group, chord

@task(queue="default", max_retries=3, rate_limit="10/m")
def process_order(order_id: int):
    """Process a single order with automatic retries and rate limiting."""
    result = validate_and_charge(order_id)
    return {"order_id": order_id, "status": "completed", "result": result}

@task(priority=9)
def send_notification(user_id: int, message: str):
    """High-priority notification task."""
    return notify(user_id, message)

workflow = chain(
    process_order.s(order_id=42),
    send_notification.s(user_id=1, message="Order complete"),
)
workflow.apply_async()

batch = group(process_order.s(order_id=i) for i in range(100))
batch.apply_async()
```

<br />

<h2 id="project-structure">Project Structure</h2>

```
taskorbit/
├── taskorbit/
│   ├── __init__.py
│   ├── app.py                  # Application entrypoint & configuration
│   ├── task.py                 # Task decorator & task base class
│   ├── config.py               # Global configuration management
│   ├── canvas.py               # Chain, group, chord workflows
│   ├── dag.py                  # DAG dependency resolution
│   ├── priority_queue.py       # Multi-level priority queue
│   ├── rate_limit.py           # Token bucket rate limiter
│   ├── retry.py                # Retry logic with exponential backoff
│   ├── result.py               # Result backend with TTL
│   ├── serialization.py        # Message serialization layer
│   ├── exceptions.py           # Custom exception hierarchy
│   ├── broker/
│   │   ├── __init__.py
│   │   ├── base.py             # Abstract broker interface
│   │   ├── redis_broker.py     # Redis-backed broker
│   │   └── memory_broker.py    # In-memory broker for testing
│   ├── worker/
│   │   ├── __init__.py
│   │   ├── pool.py             # Prefork worker pool
│   │   ├── consumer.py         # Message consumer loop
│   │   └── heartbeat.py        # Worker heartbeat & health
│   ├── scheduling/
│   │   ├── __init__.py
│   │   ├── cron.py             # Cron expression parser
│   │   ├── periodic.py         # Periodic task runner
│   │   └── delayed.py          # Delayed task scheduling
│   └── monitoring/
│       ├── __init__.py
│       ├── api.py              # FastAPI monitoring endpoints
│       └── collector.py        # Metrics collection & aggregation
├── frontend/
│   ├── src/
│   │   ├── App.vue             # Root Vue component
│   │   ├── main.ts             # Application bootstrap
│   │   ├── api/                # API client layer
│   │   ├── components/         # Reusable UI components
│   │   ├── views/              # Dashboard views
│   │   ├── stores/             # Pinia state management
│   │   ├── router/             # Vue Router configuration
│   │   └── types/              # TypeScript type definitions
│   ├── vite.config.ts
│   └── package.json
├── tests/
├── Dockerfile
├── docker-compose.yml
├── Makefile
├── pyproject.toml
└── requirements.txt
```

<br />

<h2 id="tech-stack">Tech Stack</h2>

<h3>Backend</h3>

<p>
  <img src="https://img.shields.io/badge/Python_3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white" alt="Redis" />
  <img src="https://img.shields.io/badge/Pydantic-E92063?style=for-the-badge&logo=pydantic&logoColor=white" alt="Pydantic" />
  <img src="https://img.shields.io/badge/Uvicorn-2D3748?style=for-the-badge&logo=gunicorn&logoColor=white" alt="Uvicorn" />
</p>

<h3>Frontend</h3>

<p>
  <img src="https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white" alt="TypeScript" />
  <img src="https://img.shields.io/badge/Vue.js_3-4FC08D?style=for-the-badge&logo=vuedotjs&logoColor=white" alt="Vue.js" />
  <img src="https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white" alt="Vite" />
  <img src="https://img.shields.io/badge/Pinia-FFD859?style=for-the-badge&logo=vuedotjs&logoColor=000" alt="Pinia" />
  <img src="https://img.shields.io/badge/Chart.js-FF6384?style=for-the-badge&logo=chartdotjs&logoColor=white" alt="Chart.js" />
</p>

<h3>Infrastructure</h3>

<p>
  <img src="https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker" />
  <img src="https://img.shields.io/badge/Docker_Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker Compose" />
  <img src="https://img.shields.io/badge/Pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white" alt="Pytest" />
  <img src="https://img.shields.io/badge/Ruff-D7FF64?style=for-the-badge&logo=ruff&logoColor=000" alt="Ruff" />
</p>

<br />

<h2 id="api-reference">API Reference</h2>

<table>
  <thead>
    <tr>
      <th>Method</th>
      <th>Endpoint</th>
      <th>Description</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>GET</code></td>
      <td><code>/api/tasks</code></td>
      <td>List all registered tasks with metadata</td>
    </tr>
    <tr>
      <td><code>GET</code></td>
      <td><code>/api/tasks/{task_id}</code></td>
      <td>Get task status and result by ID</td>
    </tr>
    <tr>
      <td><code>POST</code></td>
      <td><code>/api/tasks/{task_name}/run</code></td>
      <td>Submit a task for execution</td>
    </tr>
    <tr>
      <td><code>DELETE</code></td>
      <td><code>/api/tasks/{task_id}</code></td>
      <td>Revoke a pending or active task</td>
    </tr>
    <tr>
      <td><code>GET</code></td>
      <td><code>/api/workers</code></td>
      <td>List active workers with heartbeat status</td>
    </tr>
    <tr>
      <td><code>GET</code></td>
      <td><code>/api/workers/{worker_id}</code></td>
      <td>Get detailed worker metrics</td>
    </tr>
    <tr>
      <td><code>GET</code></td>
      <td><code>/api/queues</code></td>
      <td>Queue depths and throughput per queue</td>
    </tr>
    <tr>
      <td><code>GET</code></td>
      <td><code>/api/metrics</code></td>
      <td>Aggregated system metrics snapshot</td>
    </tr>
    <tr>
      <td><code>GET</code></td>
      <td><code>/api/metrics/history</code></td>
      <td>Historical metrics with time range filter</td>
    </tr>
    <tr>
      <td><code>WS</code></td>
      <td><code>/api/ws/events</code></td>
      <td>Real-time event stream via WebSocket</td>
    </tr>
  </tbody>
</table>

<br />

<h2 id="dashboard">Dashboard</h2>

<p>The Vue.js monitoring dashboard provides real-time visibility into your task infrastructure:</p>

<ul>
  <li><strong>Worker Overview</strong> &mdash; Live worker status, CPU and memory utilization, tasks processed per worker</li>
  <li><strong>Task Monitor</strong> &mdash; Real-time task state transitions (pending, running, completed, failed, retrying)</li>
  <li><strong>Queue Metrics</strong> &mdash; Queue depth charts, enqueue/dequeue rates, priority distribution breakdown</li>
  <li><strong>Throughput Graphs</strong> &mdash; Tasks per second over time with success/failure ratio overlays</li>
  <li><strong>Failure Analysis</strong> &mdash; Error aggregation by exception type, retry rate tracking, dead-letter inspection</li>
  <li><strong>DAG Visualizer</strong> &mdash; Interactive dependency graph rendering with execution status per node</li>
  <li><strong>Rate Limit Status</strong> &mdash; Token bucket fill levels and throttle event history per task type</li>
  <li><strong>WebSocket Events</strong> &mdash; Live event feed with filtering by task name, worker, or status</li>
</ul>

<br />

<h2 id="docker">Docker</h2>

```bash
docker-compose up --build
```

```yaml
services:
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  worker:
    build: .
    command: python -m taskorbit worker --concurrency 8
    depends_on:
      - redis

  api:
    build: .
    command: uvicorn taskorbit.monitoring.api:app --host 0.0.0.0 --port 8000
    ports:
      - "8000:8000"
    depends_on:
      - redis

  dashboard:
    build: ./frontend
    ports:
      - "5173:5173"
    depends_on:
      - api
```

<br />

<h2 id="license">License</h2>

<p>This project is licensed under the MIT License. See the <a href="LICENSE">LICENSE</a> file for details.</p>

<br />

<p align="center">
  Built with &#10084;&#65039; by <strong>panaceya</strong>
  <br />
  <a href="https://github.com/N3XT3R1337">github.com/N3XT3R1337</a>
</p>

<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=6,11,20&height=120&section=footer" width="100%" />
</p>
