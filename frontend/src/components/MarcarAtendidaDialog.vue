<template>
  <v-dialog
    :model-value="modelValue"
    :max-width="xs ? undefined : 520"
    :fullscreen="xs"
    persistent
    scrollable
    @update:model-value="cerrar"
  >
    <v-card rounded="lg">
      <v-card-title class="text-h6 font-weight-bold pa-5 pb-0">Marcar como atendida</v-card-title>
      <v-card-text class="pa-5">
        <v-alert
          v-if="error"
          role="alert"
          type="error"
          variant="tonal"
          density="compact"
          closable
          class="mb-4"
          @click:close="error = ''"
        >
          {{ error }}
        </v-alert>

        <p class="text-body-2 mb-4">
          La incidencia dejará de estar pendiente de seguimiento.
          <template v-if="incidencia?.cuadro_nombre">
            Cuadro: <strong>{{ incidencia.cuadro_nombre }}</strong>.
          </template>
        </p>

        <div v-if="incidencia?.descripcion" class="text-caption text-medium-emphasis mb-4 pre-wrap">
          {{ incidencia.descripcion }}
        </div>

        <div v-if="accionesPrevias" class="mb-4">
          <div class="text-caption text-medium-emphasis mb-1">Acciones ya registradas</div>
          <div class="text-body-2 pre-wrap acciones-previas">{{ accionesPrevias }}</div>
        </div>

        <v-textarea
          v-model="acciones"
          label="Acciones tomadas (opcional)"
          variant="outlined"
          rows="3"
          auto-grow
          counter
          :maxlength="maxNuevo"
          :disabled="cargando"
          :hint="accionesPrevias ? 'Se añadirán a las acciones ya registradas' : ''"
          persistent-hint
        />
      </v-card-text>
      <v-card-actions class="pa-5 pt-0">
        <v-spacer />
        <v-btn variant="text" class="text-none text-body-1" :disabled="guardando" @click="cerrar">Cancelar</v-btn>
        <v-btn
          color="success"
          variant="flat"
          class="text-none text-body-1"
          prepend-icon="mdi-check"
          :loading="guardando"
          :disabled="cargando"
          @click="confirmar"
        >
          Marcar como atendida
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useDisplay } from 'vuetify'
import { incidenciaCuadroApi } from '../api/incidenciaCuadro'
import { normalizeApiError } from '../utils/error'
import { useToast } from '../composables/useToast'

// Límite de acciones_tomadas en el backend (IncidenciaUpdate).
const MAX_ACCIONES = 2000

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  // Basta con { id, cuadro_nombre?, descripcion? }: las acciones ya
  // registradas se leen del backend al abrir.
  incidencia: { type: Object, default: null },
})
const emit = defineEmits(['update:modelValue', 'saved'])

const { xs } = useDisplay()
const toast = useToast()

const acciones = ref('')
const accionesPrevias = ref('')
const cargando = ref(false)
const guardando = ref(false)
const error = ref('')

// Deja sitio para las acciones previas y el salto de línea que las separa.
const maxNuevo = computed(() =>
  Math.max(1, MAX_ACCIONES - (accionesPrevias.value ? accionesPrevias.value.length + 1 : 0)),
)

watch(
  () => props.modelValue,
  async (abierto) => {
    if (!abierto || !props.incidencia) return
    acciones.value = ''
    error.value = ''
    accionesPrevias.value = props.incidencia.acciones_tomadas || ''
    cargando.value = true
    try {
      const { data } = await incidenciaCuadroApi.obtener(props.incidencia.id)
      accionesPrevias.value = data.acciones_tomadas || ''
    } catch (e) {
      error.value = normalizeApiError(e, 'No se pudo cargar la incidencia')
    } finally {
      cargando.value = false
    }
  },
)

function cerrar() {
  if (guardando.value) return
  emit('update:modelValue', false)
}

async function confirmar() {
  if (!props.incidencia) return
  guardando.value = true
  error.value = ''
  try {
    const payload = { requiere_seguimiento: false }
    const nuevo = acciones.value.trim()
    if (nuevo) {
      payload.acciones_tomadas = accionesPrevias.value ? `${accionesPrevias.value}\n${nuevo}` : nuevo
    }
    await incidenciaCuadroApi.editar(props.incidencia.id, payload)
    toast.success('Incidencia marcada como atendida')
    emit('saved')
    emit('update:modelValue', false)
  } catch (e) {
    error.value = normalizeApiError(e, 'No se pudo marcar la incidencia como atendida')
  } finally {
    guardando.value = false
  }
}
</script>

<style scoped>
.pre-wrap {
  white-space: pre-wrap;
}

.acciones-previas {
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(var(--v-theme-on-surface), 0.04);
}
</style>
