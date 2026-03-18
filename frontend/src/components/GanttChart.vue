<template>
  <div ref="containerRef" class="gantt-container">
    <svg ref="svgRef"></svg>
    <div ref="tooltipRef" class="gantt-tooltip" :style="tooltipStyle" v-show="tooltipVisible">
      <div class="tooltip-title">{{ tooltipData.name }}</div>
      <div class="tooltip-row">
        <span>Worker:</span>
        <span>{{ tooltipData.worker }}</span>
      </div>
      <div class="tooltip-row">
        <span>Duration:</span>
        <span>{{ tooltipData.duration }}</span>
      </div>
      <div class="tooltip-row">
        <span>Status:</span>
        <span :class="'tt-' + tooltipData.status">{{ tooltipData.status }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted, reactive } from 'vue'
import * as d3 from 'd3'
import type { TimelineEvent } from '@/types'
import { TaskStatus } from '@/types'

const props = defineProps<{
  events: TimelineEvent[]
  width?: number
  height?: number
}>()

const containerRef = ref<HTMLDivElement>()
const svgRef = ref<SVGSVGElement>()
const tooltipRef = ref<HTMLDivElement>()
const tooltipVisible = ref(false)
const tooltipStyle = reactive({ left: '0px', top: '0px' })
const tooltipData = reactive({ name: '', worker: '', duration: '', status: '' })

function statusColor(status: TaskStatus | string): string {
  switch (status) {
    case TaskStatus.SUCCESS: return '#10b981'
    case TaskStatus.FAILURE: return '#ef4444'
    case TaskStatus.STARTED: return '#3b82f6'
    case TaskStatus.PENDING: return '#6b7280'
    case TaskStatus.RETRY: return '#f59e0b'
    default: return '#6b7280'
  }
}

function formatDuration(ms: number): string {
  if (ms < 1000) return ms.toFixed(0) + 'ms'
  return (ms / 1000).toFixed(2) + 's'
}

function render() {
  if (!svgRef.value || !containerRef.value || props.events.length === 0) return

  const container = containerRef.value
  const margin = { top: 30, right: 20, bottom: 40, left: 140 }
  const w = (props.width || container.clientWidth) - margin.left - margin.right
  const h = (props.height || 400) - margin.top - margin.bottom

  d3.select(svgRef.value).selectAll('*').remove()

  const svg = d3.select(svgRef.value)
    .attr('width', w + margin.left + margin.right)
    .attr('height', h + margin.top + margin.bottom)
    .append('g')
    .attr('transform', `translate(${margin.left},${margin.top})`)

  const workers = [...new Set(props.events.map(e => e.worker_id))]
  const now = new Date()

  const timeExtent = d3.extent(props.events, e => new Date(e.start_time)) as [Date, Date]
  const maxEnd = d3.max(props.events, e => e.end_time ? new Date(e.end_time) : now) || now

  const xScale = d3.scaleTime()
    .domain([timeExtent[0], maxEnd])
    .range([0, w])

  const yScale = d3.scaleBand()
    .domain(workers)
    .range([0, h])
    .padding(0.3)

  svg.append('g')
    .attr('transform', `translate(0,${h})`)
    .call(d3.axisBottom(xScale).ticks(6).tickFormat(d => d3.timeFormat('%H:%M:%S')(d as Date)))
    .selectAll('text')
    .style('fill', '#94a3b8')
    .style('font-size', '11px')

  svg.append('g')
    .call(d3.axisLeft(yScale).tickFormat(d => (d as string).slice(0, 12)))
    .selectAll('text')
    .style('fill', '#94a3b8')
    .style('font-size', '11px')

  svg.selectAll('.domain, .tick line')
    .style('stroke', 'rgba(148, 163, 184, 0.15)')

  svg.selectAll('.grid-line')
    .data(yScale.domain())
    .enter()
    .append('line')
    .attr('x1', 0)
    .attr('x2', w)
    .attr('y1', d => (yScale(d) || 0) + yScale.bandwidth() / 2)
    .attr('y2', d => (yScale(d) || 0) + yScale.bandwidth() / 2)
    .attr('stroke', 'rgba(148, 163, 184, 0.06)')

  svg.selectAll('.task-bar')
    .data(props.events)
    .enter()
    .append('rect')
    .attr('class', 'task-bar')
    .attr('x', d => xScale(new Date(d.start_time)))
    .attr('y', d => yScale(d.worker_id) || 0)
    .attr('width', d => {
      const end = d.end_time ? new Date(d.end_time) : now
      return Math.max(2, xScale(end) - xScale(new Date(d.start_time)))
    })
    .attr('height', yScale.bandwidth())
    .attr('rx', 4)
    .attr('fill', d => statusColor(d.status))
    .attr('opacity', 0.85)
    .style('cursor', 'pointer')
    .on('mouseenter', (event: MouseEvent, d: TimelineEvent) => {
      tooltipVisible.value = true
      tooltipData.name = d.task_name
      tooltipData.worker = d.worker_id.slice(0, 12)
      const end = d.end_time ? new Date(d.end_time) : now
      tooltipData.duration = formatDuration(end.getTime() - new Date(d.start_time).getTime())
      tooltipData.status = d.status
      const rect = container.getBoundingClientRect()
      tooltipStyle.left = (event.clientX - rect.left + 10) + 'px'
      tooltipStyle.top = (event.clientY - rect.top - 10) + 'px'
    })
    .on('mouseleave', () => {
      tooltipVisible.value = false
    })
}

let resizeObserver: ResizeObserver | null = null

onMounted(() => {
  render()
  if (containerRef.value) {
    resizeObserver = new ResizeObserver(() => render())
    resizeObserver.observe(containerRef.value)
  }
})

onUnmounted(() => {
  if (resizeObserver) resizeObserver.disconnect()
})

watch(() => props.events, render, { deep: true })
</script>

<style scoped>
.gantt-container {
  position: relative;
  width: 100%;
  overflow-x: auto;
}

.gantt-container svg {
  display: block;
}

.gantt-tooltip {
  position: absolute;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 8px;
  padding: 12px;
  pointer-events: none;
  z-index: 100;
  min-width: 180px;
}

.tooltip-title {
  font-weight: 600;
  color: #e2e8f0;
  margin-bottom: 8px;
  font-size: 13px;
}

.tooltip-row {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  padding: 2px 0;
  gap: 12px;
}

.tooltip-row span:first-child {
  color: #94a3b8;
}

.tooltip-row span:last-child {
  color: #e2e8f0;
  font-weight: 500;
}

.tt-SUCCESS { color: #10b981 !important; }
.tt-FAILURE { color: #ef4444 !important; }
.tt-STARTED { color: #3b82f6 !important; }
.tt-PENDING { color: #6b7280 !important; }
</style>
