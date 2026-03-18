<template>
  <div ref="containerRef" class="heatmap-container">
    <svg ref="svgRef"></svg>
    <div ref="tooltipRef" class="heatmap-tooltip" :style="tooltipStyle" v-show="tooltipVisible">
      <div>{{ tooltipData.day }} at {{ tooltipData.hour }}:00</div>
      <div class="tooltip-count">{{ tooltipData.count }} failures</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted, reactive } from 'vue'
import * as d3 from 'd3'

const props = defineProps<{
  data: { day: number; hour: number; count: number }[]
}>()

const containerRef = ref<HTMLDivElement>()
const svgRef = ref<SVGSVGElement>()
const tooltipRef = ref<HTMLDivElement>()
const tooltipVisible = ref(false)
const tooltipStyle = reactive({ left: '0px', top: '0px' })
const tooltipData = reactive({ day: '', hour: '', count: 0 })

const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const hours = Array.from({ length: 24 }, (_, i) => i)

function render() {
  if (!svgRef.value || !containerRef.value) return

  const container = containerRef.value
  const margin = { top: 30, right: 20, bottom: 40, left: 60 }
  const w = container.clientWidth - margin.left - margin.right
  const h = 220

  d3.select(svgRef.value).selectAll('*').remove()

  const svg = d3.select(svgRef.value)
    .attr('width', w + margin.left + margin.right)
    .attr('height', h + margin.top + margin.bottom)
    .append('g')
    .attr('transform', `translate(${margin.left},${margin.top})`)

  const xScale = d3.scaleBand<number>()
    .domain(hours)
    .range([0, w])
    .padding(0.05)

  const yScale = d3.scaleBand<number>()
    .domain([0, 1, 2, 3, 4, 5, 6])
    .range([0, h])
    .padding(0.05)

  const maxCount = d3.max(props.data, d => d.count) || 1

  const colorScale = d3.scaleSequential()
    .domain([0, maxCount])
    .interpolator(d3.interpolateRgbBasis(['#0f172a', '#7f1d1d', '#dc2626', '#fca5a5']))

  svg.append('g')
    .attr('transform', `translate(0,${h})`)
    .call(d3.axisBottom(xScale).tickFormat(d => `${d}`).tickValues(hours.filter(h => h % 3 === 0)))
    .selectAll('text')
    .style('fill', '#94a3b8')
    .style('font-size', '11px')

  svg.append('g')
    .call(d3.axisLeft(yScale).tickFormat(d => days[d as number]))
    .selectAll('text')
    .style('fill', '#94a3b8')
    .style('font-size', '11px')

  svg.selectAll('.domain, .tick line').style('stroke', 'transparent')

  const dataMap = new Map<string, number>()
  props.data.forEach(d => dataMap.set(`${d.day}-${d.hour}`, d.count))

  const cells: { day: number; hour: number; count: number }[] = []
  for (let d = 0; d < 7; d++) {
    for (let h = 0; h < 24; h++) {
      cells.push({ day: d, hour: h, count: dataMap.get(`${d}-${h}`) || 0 })
    }
  }

  svg.selectAll('.cell')
    .data(cells)
    .enter()
    .append('rect')
    .attr('x', d => xScale(d.hour) || 0)
    .attr('y', d => yScale(d.day) || 0)
    .attr('width', xScale.bandwidth())
    .attr('height', yScale.bandwidth())
    .attr('rx', 3)
    .attr('fill', d => colorScale(d.count))
    .style('cursor', 'pointer')
    .on('mouseenter', (event: MouseEvent, d) => {
      tooltipVisible.value = true
      tooltipData.day = days[d.day]
      tooltipData.hour = String(d.hour).padStart(2, '0')
      tooltipData.count = d.count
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

watch(() => props.data, render, { deep: true })
</script>

<style scoped>
.heatmap-container {
  position: relative;
  width: 100%;
}

.heatmap-container svg {
  display: block;
}

.heatmap-tooltip {
  position: absolute;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 8px;
  padding: 10px 14px;
  pointer-events: none;
  z-index: 100;
  font-size: 12px;
  color: #e2e8f0;
}

.tooltip-count {
  font-weight: 600;
  color: #ef4444;
  margin-top: 4px;
}
</style>
