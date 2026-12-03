<template>
  <v-dialog
    :model-value="modelValue"
    :max-width="xs ? undefined : 900"
    :fullscreen="xs"
    scrollable
    persistent
    @update:model-value="cerrar"
  >
    <v-card rounded="lg">
      <v-card-title class="d-flex align-center ga-2 pa-5 pb-2">
        <span class="text-h6 font-weight-bold">Importar desde Excel</span>
        <v-chip size="small" variant="tonal" color="primary">{{ etiquetaTipo }}</v-chip>
        <v-spacer />
        <v-btn
          icon="mdi-close"
          variant="text"
          aria-label="Cerrar"
          :disabled="ocupado"
          @click="cerrar"
        />
      </v-card-title>

      <v-card-text class="pa-5 pt-2">
        <v-alert
          v-if="error"
          role="alert"
          type="error"
          variant="tonal"
          density="compact"
          closable
          class="mb-4"
          @click:close="error = null"
        >
          {{ error }}
        </v-alert>

        <!-- Paso 1: elegir el archivo -->
        <template v-if="paso === 'subir'">
          <p class="text-body-2 text-medium-emphasis mb-4">
            Descargue la plantilla, complétela en Excel y súbala aquí. Solo se importan
            las filas correctas; las demás se pueden corregir y reintentar.
          </p>

          <v-btn
            variant="tonal"
            prepend-icon="mdi-download"
            class="mb-6"
            :loading="descargandoPlantilla"
            @click="descargarPlantilla"
          >
            Descargar plantilla
          </v-btn>

          <v-file-input
            v-model="archivo"
            label="Archivo de Excel (.xlsx)"
            accept=".xlsx"
            prepend-icon=""
            prepend-inner-icon="mdi-microsoft-excel"
            variant="outlined"
            density="comfortable"
            :rules="reglasArchivo"
            :disabled="ocupado"
            show-size
            hide-details="auto"
          />

          <p class="text-caption text-medium-emphasis mt-2">
            Máximo 2 MB y 2000 filas por archivo.
          </p>
        </template>

        <!-- Paso 2: vista previa -->
        <template v-else-if="paso === 'previa'">
          <div class="d-flex flex-wrap ga-2 mb-4">
            <v-chip color="success" variant="tonal" prepend-icon="mdi-check-circle-outline">
              {{ plural(preview.nuevas, 'fila lista', 'filas listas') }}
            </v-chip>
            <v-chip
              :color="preview.con_error ? 'error' : 'default'"
              variant="tonal"
              prepend-icon="mdi-alert-circle-outline"
            >
              {{ plural(preview.con_error, 'fila con error', 'filas con error') }}
            </v-chip>
            <v-chip variant="tonal">{{ plural(preview.total_filas, 'fila leída', 'filas leídas') }}</v-chip>
          </div>

          <v-alert
            v-if="preview.archivo_ya_importado"
            type="info"
            variant="tonal"
            density="compact"
            class="mb-4"
          >
            Todos los registros de este archivo ya existen en el sistema. No hay nada
            nuevo que importar.
          </v-alert>

          <v-tabs v-model="pestana" density="compact" class="mb-2">
            <v-tab value="nuevas">Se importarán ({{ preview.nuevas }})</v-tab>
            <v-tab value="errores">Con error ({{ preview.con_error }})</v-tab>
          </v-tabs>

          <v-window v-model="pestana">
            <v-window-item value="nuevas">
              <v-data-table
                :headers="cabecerasNuevas"
                :items="filasNuevas"
                item-value="fila"
                density="compact"
                :items-per-page="10"
                no-data-text="No hay filas válidas"
                class="text-body-2"
              >
                <template #[`item.avisos`]="{ item }">
                  <span v-if="!item.avisos.length" class="text-medium-emphasis">—</span>
                  <span v-else class="text-warning">{{ item.avisos.join(' ') }}</span>
                </template>
              </v-data-table>
            </v-window-item>

            <v-window-item value="errores">
              <v-data-table
                :headers="cabecerasErrores"
                :items="filasError"
                item-value="fila"
                density="compact"
                :items-per-page="10"
                no-data-text="No hay filas con error"
                class="text-body-2"
              >
                <template #[`item.motivos`]="{ item }">
                  <span class="text-error">{{ item.motivos.join(' · ') }}</span>
                </template>
              </v-data-table>
            </v-window-item>
          </v-window>

          <p v-if="filasOcultas" class="text-caption text-medium-emphasis mt-2">
            La tabla muestra las primeras {{ LIMITE_TABLA }} filas de cada grupo; la
            importación se aplica al archivo completo.
          </p>

          <v-alert
            v-if="!preview.nuevas"
            type="warning"
            variant="tonal"
            density="compact"
            class="mt-4"
          >
            Ninguna fila se puede importar. Descargue el archivo de errores, corrija lo
            que indica la columna «Motivo» y vuelva a subirlo.
          </v-alert>
        </template>

        <!-- Paso 3: resultado -->
        <template v-else>
          <v-alert
            type="success"
            variant="tonal"
            class="mb-4"
            icon="mdi-check-circle-outline"
          >
            Se {{ resumen.creados === 1 ? 'importó' : 'importaron' }}
            {{ plural(resumen.creados, sustantivo.singular, sustantivo.plural) }}
            correctamente.
          </v-alert>

          <v-alert
            v-if="resumen.con_error"
            type="warning"
            variant="tonal"
            density="compact"
          >
            {{ plural(resumen.con_error, 'fila quedó fuera', 'filas quedaron fuera') }} por
            errores. Descargue el archivo con esos errores, corríjalos y vuelva a importar
            solo esas filas.
          </v-alert>
        </template>
      </v-card-text>

      <v-divider />

      <v-card-actions class="pa-4">
        <v-btn variant="text" :disabled="ocupado" @click="cerrar">
          {{ paso === 'resultado' ? 'Cerrar' : 'Cancelar' }}
        </v-btn>
        <v-spacer />

        <template v-if="paso === 'subir'">
          <v-btn
            color="primary"
            prepend-icon="mdi-file-check-outline"
            :disabled="!archivoSeleccionado"
            :loading="ocupado"
            @click="validarArchivo"
          >
            Validar archivo
          </v-btn>
        </template>

        <template v-else-if="paso === 'previa'">
          <v-btn
            v-if="preview.con_error"
            variant="tonal"
            prepend-icon="mdi-download"
            :loading="descargandoErrores"
            @click="descargarErrores(filasError)"
          >
            Descargar errores ({{ preview.con_error }})
          </v-btn>
          <v-btn variant="text" :disabled="ocupado" @click="volver">Atrás</v-btn>
          <v-btn
            color="primary"
            prepend-icon="mdi-upload"
            :disabled="!preview.nuevas"
            :loading="ocupado"
            @click="importar"
          >
            Importar {{ preview.nuevas }}
          </v-btn>
        </template>

        <template v-else>
          <v-btn
            v-if="resumen.con_error"
            variant="tonal"
            prepend-icon="mdi-download"
            :loading="descargandoErrores"
            @click="descargarErrores(resumen.filas_error)"
          >
            Descargar errores ({{ resumen.con_error }})
          </v-btn>
          <v-btn color="primary" @click="cerrar">Listo</v-btn>
        </template>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useDisplay } from 'vuetify'
import { importacionApi } from '../api/importacion'
import { normalizeApiError } from '../utils/error'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  tipo: {
    type: String,
    required: true,
    validator: (v) => ['asp', 'cuadros', 'cargos', 'postas', 'turnos'].includes(v),
  },
})

const emit = defineEmits(['update:modelValue', 'importado'])

const LIMITE_TABLA = 200

const { xs } = useDisplay()

const paso = ref('subir')
const pestana = ref('nuevas')
const archivo = ref(null)
const ocupado = ref(false)
const error = ref(null)
const descargandoPlantilla = ref(false)
const descargandoErrores = ref(false)
const preview = ref({ total_filas: 0, nuevas: 0, con_error: 0, archivo_ya_importado: false, filas: [] })
const resumen = ref({ creados: 0, con_error: 0, filas_error: [] })

const ETIQUETAS = {
  asp: 'ASP',
  cuadros: 'Cuadros',
  cargos: 'Cargos',
  postas: 'Postas',
  turnos: 'Turnos',
}

const SUSTANTIVOS = {
  asp: { singular: 'persona', plural: 'personas' },
  cuadros: { singular: 'cuadro', plural: 'cuadros' },
  cargos: { singular: 'cargo', plural: 'cargos' },
  postas: { singular: 'posta', plural: 'postas' },
  turnos: { singular: 'turno', plural: 'turnos' },
}

const etiquetaTipo = computed(() => ETIQUETAS[props.tipo] || props.tipo)
const sustantivo = computed(
  () => SUSTANTIVOS[props.tipo] || { singular: 'registro', plural: 'registros' },
)

function primerArchivo(valor) {
  return Array.isArray(valor) ? valor[0] || null : valor || null
}

const archivoSeleccionado = computed(() => primerArchivo(archivo.value))

const reglasArchivo = [
  (valor) => !!primerArchivo(valor) || 'Seleccione un archivo',
  (valor) => {
    const file = primerArchivo(valor)
    return !file || /\.xlsx$/i.test(file.name) || 'Solo se acepta .xlsx'
  },
]

// Las columnas dependen del tipo de importación: el backend manda `detalle`.
const columnasDetalle = computed(() => {
  const filas = preview.value.filas || []
  const primera = filas.find((fila) => fila.detalle && Object.keys(fila.detalle).length)
  return primera ? Object.keys(primera.detalle) : []
})

function filasTabla(filas) {
  const columnas = columnasDetalle.value
  return filas.slice(0, LIMITE_TABLA).map((fila) => {
    const plano = {
      fila: fila.fila,
      avisos: fila.avisos || [],
      motivos: fila.motivos || [],
    }
    columnas.forEach((columna, indice) => {
      plano[`c${indice}`] = fila.detalle?.[columna] ?? ''
    })
    return plano
  })
}

const filasNuevas = computed(() =>
  filasTabla(preview.value.filas.filter((fila) => fila.estado === 'nueva')),
)
const filasError = computed(() =>
  filasTabla(preview.value.filas.filter((fila) => fila.estado === 'error')),
)
const filasOcultas = computed(
  () => preview.value.nuevas > LIMITE_TABLA || preview.value.con_error > LIMITE_TABLA,
)

const cabecerasDetalle = computed(() =>
  columnasDetalle.value.map((columna, indice) => ({ title: columna, key: `c${indice}` })),
)

const cabecerasNuevas = computed(() => [
  { title: 'Fila', key: 'fila', width: 64 },
  ...cabecerasDetalle.value,
  { title: 'Avisos', key: 'avisos' },
])

const cabecerasErrores = computed(() => [
  { title: 'Fila', key: 'fila', width: 64 },
  ...cabecerasDetalle.value,
  { title: 'Motivo', key: 'motivos' },
])

function plural(cantidad, singular, plural_) {
  return `${cantidad} ${cantidad === 1 ? singular : plural_}`
}

function reiniciar() {
  paso.value = 'subir'
  pestana.value = 'nuevas'
  archivo.value = null
  ocupado.value = false
  error.value = null
  preview.value = { total_filas: 0, nuevas: 0, con_error: 0, archivo_ya_importado: false, filas: [] }
  resumen.value = { creados: 0, con_error: 0, filas_error: [] }
}

function cerrar() {
  if (ocupado.value) return
  emit('update:modelValue', false)
}

function volver() {
  paso.value = 'subir'
  error.value = null
}

async function descargarPlantilla() {
  descargandoPlantilla.value = true
  error.value = null
  try {
    await importacionApi.plantilla(props.tipo)
  } catch (e) {
    error.value = normalizeApiError(e, 'No se pudo descargar la plantilla')
  } finally {
    descargandoPlantilla.value = false
  }
}

async function validarArchivo() {
  const file = archivoSeleccionado.value
  if (!file) return
  ocupado.value = true
  error.value = null
  try {
    const { data } = await importacionApi.validar(props.tipo, file)
    preview.value = data
    pestana.value = data.con_error ? 'errores' : 'nuevas'
    paso.value = 'previa'
  } catch (e) {
    error.value = normalizeApiError(e, 'No se pudo leer el archivo')
  } finally {
    ocupado.value = false
  }
}

async function importar() {
  const file = archivoSeleccionado.value
  if (!file) return
  ocupado.value = true
  error.value = null
  try {
    const { data } = await importacionApi.confirmar(props.tipo, file)
    resumen.value = data
    paso.value = 'resultado'
    emit('importado', data)
  } catch (e) {
    error.value = normalizeApiError(e, 'No se pudo completar la importación')
  } finally {
    ocupado.value = false
  }
}

async function descargarErrores(filas) {
  descargandoErrores.value = true
  error.value = null
  try {
    await importacionApi.errores(props.tipo, filas)
  } catch (e) {
    error.value = normalizeApiError(e, 'No se pudo descargar el archivo de errores')
  } finally {
    descargandoErrores.value = false
  }
}

watch(
  () => props.modelValue,
  (abierto) => {
    if (abierto) reiniciar()
  },
)
</script>
