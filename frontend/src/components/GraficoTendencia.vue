<template>
  <div class="grafico-tendencia">
    <div v-if="!hayDatos" class="text-body-2 text-medium-emphasis text-center py-8">
      Sin guardias registradas en el periodo
    </div>
    <template v-else>
      <svg
        :viewBox="`0 0 ${ancho} ${ALTO + 26}`"
        class="grafico-tendencia-svg"
        role="img"
        :aria-label="descripcion"
      >
        <!-- Líneas guía -->
        <g class="guia">
          <line v-for="y in guias" :key="y" x1="0" :x2="ancho" :y1="y" :y2="y" />
        </g>

        <g v-for="(barra, i) in barras" :key="barra.fecha">
          <title>{{ barra.titulo }}</title>
          <rect
            :x="i * SLOT + PAD"
            y="0"
            :width="SLOT - PAD * 2"
            :height="ALTO"
            class="hit"
            :class="{ hoy: barra.esHoy }"
          />
          <rect
            v-for="seg in barra.segmentos"
            :key="seg.clave"
            :x="i * SLOT + PAD"
            :y="seg.y"
            :width="SLOT - PAD * 2"
            :height="seg.alto"
            :fill="seg.color"
            rx="2"
          />
          <text
            :x="i * SLOT + SLOT / 2"
            :y="ALTO + 16"
            text-anchor="middle"
            class="etiqueta"
            :class="{ 'etiqueta-hoy': barra.esHoy }"
          >
            {{ barra.etiqueta }}
          </text>
        </g>
      </svg>

      <div class="d-flex flex-wrap justify-center ga-4 mt-2">
        <div v-for="s in leyenda" :key="s.clave" class="d-flex align-center ga-1 text-caption text-medium-emphasis">
          <span class="punto" :style="{ background: s.color }" />
          {{ s.label }}
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  dias: { type: Array, default: () => [] },
  // 'asp' | 'cuadros'
  serie: { type: String, default: 'asp' },
  hoy: { type: String, default: '' },
})

const ALTO = 150
const SLOT = 40
const PAD = 7

const SERIES = {
  asp: [
    { clave: 'asp_finalizadas', label: 'Finalizadas', color: 'rgb(var(--v-theme-success))' },
    { clave: 'asp_ausentes', label: 'Ausencias', color: 'rgb(var(--v-theme-error))' },
    { clave: 'asp_pendientes', label: 'Abiertas', color: 'rgba(var(--v-theme-primary), 0.35)' },
  ],
  cuadros: [
    { clave: 'cuadros_finalizadas', label: 'Finalizadas', color: 'rgb(var(--v-theme-success))' },
    { clave: 'cuadros_incumplidas', label: 'Incumplidas', color: 'rgb(var(--v-theme-error))' },
    { clave: 'cuadros_pendientes', label: 'Abiertas', color: 'rgba(var(--v-theme-primary), 0.35)' },
  ],
}

const leyenda = computed(() => SERIES[props.serie] || SERIES.asp)
const ancho = computed(() => Math.max(1, props.dias.length) * SLOT)

const maximo = computed(() => {
  let max = 0
  for (const d of props.dias) {
    const total = leyenda.value.reduce((s, serie) => s + (d[serie.clave] || 0), 0)
    if (total > max) max = total
  }
  return max
})

const hayDatos = computed(() => maximo.value > 0)

const guias = computed(() => [0, ALTO * 0.25, ALTO * 0.5, ALTO * 0.75])

const fmtDia = new Intl.DateTimeFormat('es', { weekday: 'short', day: 'numeric', month: 'short' })

function parse(fecha) {
  const [y, m, d] = fecha.split('-').map(Number)
  return new Date(y, m - 1, d)
}

const barras = computed(() =>
  props.dias.map((d) => {
    let acumulado = 0
    const segmentos = []
    for (const serie of leyenda.value) {
      const valor = d[serie.clave] || 0
      if (!valor) continue
      const alto = (valor / maximo.value) * (ALTO - 4)
      acumulado += alto
      segmentos.push({ clave: serie.clave, color: serie.color, alto, y: ALTO - acumulado })
    }
    const fecha = parse(d.fecha)
    const detalle = leyenda.value.map((s) => `${s.label}: ${d[s.clave] || 0}`).join(' · ')
    return {
      fecha: d.fecha,
      esHoy: d.fecha === props.hoy,
      etiqueta: String(fecha.getDate()),
      titulo: `${fmtDia.format(fecha)} — ${detalle}`,
      segmentos,
    }
  }),
)

const descripcion = computed(() => {
  const totales = leyenda.value.map((s) => {
    const total = props.dias.reduce((acc, d) => acc + (d[s.clave] || 0), 0)
    return `${s.label}: ${total}`
  })
  return `Tendencia de ${props.dias.length} días. ${totales.join(', ')}`
})
</script>

<style scoped>
.grafico-tendencia-svg {
  width: 100%;
  height: auto;
  max-height: 14rem;
  display: block;
  overflow: visible;
}

.guia line {
  stroke: rgba(var(--v-border-color), 0.12);
  stroke-width: 1;
  vector-effect: non-scaling-stroke;
}

.hit {
  fill: transparent;
}

.hit.hoy {
  fill: rgba(var(--v-theme-primary), 0.06);
}

g:hover > .hit {
  fill: rgba(var(--v-theme-on-surface), 0.05);
}

.etiqueta {
  font-size: 11px;
  fill: rgba(var(--v-theme-on-surface), 0.6);
  font-variant-numeric: tabular-nums;
}

.etiqueta-hoy {
  fill: rgb(var(--v-theme-primary));
  font-weight: 700;
}

.punto {
  width: 10px;
  height: 10px;
  border-radius: 3px;
  display: inline-block;
}
</style>
