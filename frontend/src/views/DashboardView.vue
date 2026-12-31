<template>
  <div class="dashboard mx-auto">
    <v-alert
      v-if="error"
      role="alert"
      type="error"
      variant="tonal"
      density="compact"
      class="mb-4"
      closable
      @click:close="error = ''"
    >
      {{ error }}
      <template #append>
        <v-btn size="small" variant="text" class="text-none" @click="cargar()">Reintentar</v-btn>
      </template>
    </v-alert>

    <!-- Barra de estado -->
    <div class="d-flex flex-wrap align-center ga-2 mb-4">
      <div class="d-flex align-center ga-2 text-body-2 text-medium-emphasis">
        <v-icon icon="mdi-update" size="16" />
        <span v-if="actualizadoEn">Datos actualizados a las {{ actualizadoEn }}</span>
        <span v-else>Cargando datos…</span>
      </div>
      <v-spacer />
      <v-switch
        v-model="autoRefresco"
        color="primary"
        density="compact"
        hide-details
        inset
        class="flex-grow-0 auto-switch"
        label="Auto 60 s"
      />
      <v-btn
        variant="tonal"
        color="primary"
        size="small"
        prepend-icon="mdi-refresh"
        class="text-none"
        :loading="refrescando"
        @click="cargar({ silencioso: true })"
      >
        Actualizar
      </v-btn>
    </div>

    <div aria-live="polite">
      <SkeletonDashboard v-if="cargando" />

      <Transition name="fade-up" mode="out-in">
        <div v-if="!cargando && datos" key="content">
          <!-- ============================ ALERTAS ============================ -->
          <v-card class="mb-4 pa-sm-5 pa-3 dash-card">
            <div class="d-flex align-center justify-space-between mb-3">
              <div class="d-flex align-center ga-2">
                <v-icon icon="mdi-bell-alert-outline" size="20" :color="alertas.length ? 'warning' : 'success'" />
                <span class="text-subtitle-2 font-weight-bold">Requiere atención</span>
              </div>
              <div class="d-flex ga-1">
                <v-chip v-if="conteoAlertas.error" size="small" color="error" variant="tonal" label>
                  {{ conteoAlertas.error }} {{ conteoAlertas.error === 1 ? 'crítica' : 'críticas' }}
                </v-chip>
                <v-chip v-if="conteoAlertas.warning" size="small" color="warning" variant="tonal" label>
                  {{ conteoAlertas.warning }} {{ conteoAlertas.warning === 1 ? 'aviso' : 'avisos' }}
                </v-chip>
              </div>
            </div>

            <div v-if="!alertas.length" class="d-flex align-center ga-3 pa-3 rounded-lg bg-success-soft">
              <v-icon icon="mdi-check-circle-outline" color="success" />
              <span class="text-body-2">Sin pendientes. La operación de hoy está en orden.</span>
            </div>

            <div v-else class="alertas-lista">
              <button
                v-for="(a, i) in alertasVisibles"
                :key="i"
                type="button"
                class="alerta-item sgp-focus-ring"
                :class="`alerta-${a.nivel}`"
                :disabled="!a.ruta && !a.ancla"
                @click="irAlerta(a)"
              >
                <v-icon :icon="ICONO_NIVEL[a.nivel]" :color="a.nivel" size="20" class="mt-1" />
                <div class="flex-grow-1 text-left min-w-0">
                  <div class="d-flex align-center flex-wrap ga-2">
                    <span class="text-body-2 font-weight-medium">{{ a.titulo }}</span>
                    <v-chip size="x-small" variant="outlined" label>{{ MODULO_LABEL[a.modulo] }}</v-chip>
                  </div>
                  <div v-if="a.detalle" class="text-caption text-medium-emphasis mt-1 text-truncate-2">
                    {{ a.detalle }}
                  </div>
                </div>
                <v-icon
                  v-if="a.ruta || a.ancla"
                  :icon="a.ancla ? 'mdi-chevron-down' : 'mdi-chevron-right'"
                  size="20"
                  class="text-medium-emphasis mt-1"
                />
              </button>
              <v-btn
                v-if="alertas.length > LIMITE_ALERTAS"
                variant="text"
                size="small"
                class="text-none mt-1"
                :append-icon="verTodasAlertas ? 'mdi-chevron-up' : 'mdi-chevron-down'"
                @click="verTodasAlertas = !verTodasAlertas"
              >
                {{ verTodasAlertas ? 'Ver menos' : `Ver todas (${alertas.length})` }}
              </v-btn>
            </div>
          </v-card>

          <!-- ============================== KPIs ============================= -->
          <v-row dense class="mb-2">
            <v-col v-for="k in kpis" :key="k.label" cols="6" md="4" xl="2">
              <v-card
                class="kpi-card pa-4 d-flex flex-column h-100"
                :class="{ 'kpi-clickable': k.to }"
                :to="k.to"
                :aria-label="`${k.label}: ${k.value}`"
              >
                <div class="d-flex align-center ga-2 mb-3">
                  <v-avatar :color="k.color" size="32" rounded="lg" variant="tonal" class="flex-shrink-0 d-none d-sm-flex">
                    <v-icon :icon="k.icon" size="18" />
                  </v-avatar>
                  <span class="text-caption text-medium-emphasis kpi-label">{{ k.label }}</span>
                </div>
                <div class="text-h5 font-weight-bold mono" :class="k.valueClass">{{ k.value }}</div>
                <div class="text-caption text-medium-emphasis mt-1">{{ k.sub }}</div>
              </v-card>
            </v-col>
          </v-row>

          <!-- ======================= HOY: ASP + CUADROS ====================== -->
          <v-row dense class="mb-2">
            <v-col cols="12" lg="8">
              <v-card class="pa-sm-5 pa-3 h-100 dash-card">
                <div class="d-flex flex-wrap align-center justify-space-between ga-2 mb-3">
                  <div>
                    <div class="text-subtitle-2 font-weight-bold">Operativo ASP de hoy</div>
                    <div class="text-caption text-medium-emphasis">
                      {{ asp.hoy_presentes }} de {{ asp.hoy_total }} guardias con ASP presente
                    </div>
                  </div>
                  <v-btn
                    variant="text"
                    size="small"
                    color="primary"
                    class="text-none"
                    append-icon="mdi-arrow-right"
                    :to="{ name: 'guardias', query: { fecha: datos.fecha } }"
                  >
                    Ir a guardias
                  </v-btn>
                </div>

                <v-progress-linear
                  v-if="asp.hoy_total"
                  :model-value="pctPresentes"
                  :color="colorPorcentaje(pctPresentes)"
                  height="6"
                  rounded
                  class="mb-3"
                  :aria-label="`Presentes: ${pctPresentes}%`"
                />

                <v-chip-group v-model="filtroAsp" mandatory selected-class="text-primary" class="mb-2">
                  <v-chip
                    v-for="f in filtrosAsp"
                    :key="f.value"
                    :value="f.value"
                    size="small"
                    variant="outlined"
                    label
                    :disabled="f.count === 0 && f.value !== 'todas'"
                  >
                    {{ f.label }}
                    <span class="ml-1 font-weight-bold">{{ f.count }}</span>
                  </v-chip>
                </v-chip-group>

                <div v-if="!asp.guardias_hoy.length" class="text-center py-8">
                  <v-icon icon="mdi-shield-off-outline" size="40" color="grey-lighten-1" class="mb-2" />
                  <p class="text-body-2 text-medium-emphasis">No hay guardias de ASP programadas para hoy</p>
                </div>

                <template v-else>
                  <v-table v-if="!mobile" density="compact" class="tabla-hoy">
                    <thead>
                      <tr>
                        <th>ASP</th>
                        <th>Posta · turno</th>
                        <th>Horario</th>
                        <th>Estado</th>
                        <th class="text-right">Tardanza</th>
                        <th class="text-right"><span class="d-sr-only">Acciones</span></th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="g in guardiasAspFiltradas" :key="g.id">
                        <td class="font-weight-medium">{{ g.asp_nombre }}</td>
                        <td class="text-medium-emphasis">{{ g.posta_nombre }} · {{ g.turno_nombre }}</td>
                        <td class="text-medium-emphasis mono">{{ g.hora_inicio }} - {{ g.hora_fin }}</td>
                        <td>
                          <v-chip
                            :color="g.sin_llegada ? 'blue-grey' : estadoAsp(g.estado).color"
                            size="x-small"
                            variant="elevated"
                            label
                            class="font-weight-bold"
                          >
                            {{ g.sin_llegada ? 'Sin llegada registrada' : estadoAsp(g.estado).label }}
                          </v-chip>
                        </td>
                        <td class="text-right">
                          <span v-if="g.tardanza_minutos" class="text-error text-body-2">+{{ g.tardanza_minutos }} min</span>
                          <span v-else class="text-medium-emphasis">—</span>
                        </td>
                        <td class="text-right">
                          <v-btn
                            icon
                            variant="text"
                            size="small"
                            color="primary"
                            aria-label="Ver guardia"
                            @click="router.push({ name: 'guardias', query: { detalle: g.id } })"
                          >
                            <v-icon icon="mdi-eye-outline" size="18" />
                            <v-tooltip activator="parent" location="top">Ver</v-tooltip>
                          </v-btn>
                        </td>
                      </tr>
                    </tbody>
                  </v-table>

                  <div v-else class="d-flex flex-column ga-2">
                    <button
                      v-for="g in guardiasAspFiltradas"
                      :key="g.id"
                      type="button"
                      class="mini-card pa-3 text-left sgp-focus-ring"
                      @click="router.push({ name: 'guardias', query: { detalle: g.id } })"
                    >
                      <div class="d-flex align-center justify-space-between ga-2">
                        <div class="min-w-0">
                          <div class="text-body-2 font-weight-medium text-truncate">{{ g.asp_nombre }}</div>
                          <div class="text-caption text-medium-emphasis text-truncate">
                            {{ g.posta_nombre }} · {{ g.hora_inicio }} - {{ g.hora_fin }}
                          </div>
                        </div>
                        <v-chip
                          :color="g.sin_llegada ? 'blue-grey' : estadoAsp(g.estado).color"
                          size="x-small"
                          variant="elevated"
                          label
                          class="font-weight-bold flex-shrink-0"
                        >
                          {{ g.sin_llegada ? 'Sin llegada registrada' : estadoAsp(g.estado).label }}
                        </v-chip>
                      </div>
                    </button>
                  </div>

                  <div v-if="guardiasAspOcultas > 0" class="text-center mt-2">
                    <v-btn variant="text" size="small" class="text-none" @click="verTodasAsp = true">
                      Mostrar {{ guardiasAspOcultas }} más
                    </v-btn>
                  </div>
                </template>

                <template v-if="asp.dotacion_incompleta.length">
                  <v-divider class="my-4" />
                  <div id="dotacion-incompleta" ref="seccionDotacion" class="d-flex align-center ga-2 mb-1 seccion-ancla">
                    <v-icon icon="mdi-account-alert-outline" size="18" color="warning" />
                    <span class="text-body-2 font-weight-bold">Turnos con dotación incompleta</span>
                    <v-chip size="x-small" color="warning" variant="tonal" label>
                      {{ asp.dotacion_incompleta.length }}
                    </v-chip>
                  </div>
                  <div class="text-caption text-medium-emphasis mb-2">
                    Turnos con guardias hoy que aún tienen cupos libres. Canceladas y ausentes ocupan cupo.
                  </div>
                  <div class="dotacion-grid" :class="{ 'dotacion-resaltada': resaltarDotacion }">
                    <div v-for="d in dotacionVisible" :key="d.turno_id" class="dotacion-item">
                      <div class="min-w-0 flex-grow-1">
                        <div class="text-body-2 font-weight-medium text-truncate">{{ d.posta_nombre }}</div>
                        <div class="text-caption text-medium-emphasis">{{ d.turno_nombre }} · {{ d.horario }}</div>
                        <div class="text-caption text-medium-emphasis">
                          {{ motivoDotacion(d) }}
                        </div>
                      </div>
                      <div class="d-flex flex-column align-end ga-1 flex-shrink-0">
                        <div
                          class="text-body-2 font-weight-bold mono"
                          :class="d.asignados ? 'text-warning' : 'text-error'"
                          :aria-label="`${d.asignados} de ${d.requeridos} ASP`"
                        >
                          {{ d.asignados }}/{{ d.requeridos }}
                        </div>
                        <v-btn
                          size="x-small"
                          variant="tonal"
                          color="primary"
                          class="text-none"
                          prepend-icon="mdi-plus"
                          :aria-label="`Planificar guardia en ${d.posta_nombre}, ${d.turno_nombre}`"
                          @click="planificarTurno(d)"
                        >
                          Planificar
                        </v-btn>
                      </div>
                    </div>
                  </div>
                  <v-btn
                    v-if="asp.dotacion_incompleta.length > LIMITE_DOTACION"
                    variant="text"
                    size="small"
                    class="text-none mt-1"
                    @click="verTodaDotacion = !verTodaDotacion"
                  >
                    {{ verTodaDotacion ? 'Ver menos' : `Ver los ${asp.dotacion_incompleta.length} turnos` }}
                  </v-btn>
                </template>
              </v-card>
            </v-col>

            <v-col cols="12" lg="4">
              <v-card class="pa-sm-5 pa-3 h-100 dash-card">
                <div class="d-flex align-center justify-space-between mb-3">
                  <div>
                    <div class="text-subtitle-2 font-weight-bold">Cuadros de guardia hoy</div>
                    <div class="text-caption text-medium-emphasis">Responsables designados por el plan</div>
                  </div>
                  <v-btn
                    icon
                    variant="text"
                    size="small"
                    color="primary"
                    aria-label="Ir a guardias de cuadro"
                    :to="{ name: 'operativo-cuadro', query: { periodo: 'hoy' } }"
                  >
                    <v-icon icon="mdi-arrow-right" />
                  </v-btn>
                </div>

                <v-alert
                  v-if="cuadros.feriado_hoy"
                  type="info"
                  variant="tonal"
                  density="compact"
                  icon="mdi-party-popper"
                  class="mb-3"
                >
                  Feriado: {{ cuadros.feriado_hoy }}
                </v-alert>

                <div class="d-flex flex-column ga-2">
                  <div v-for="g in cuadros.guardias_hoy" :key="g.id" class="mini-card pa-3">
                    <div class="d-flex align-start ga-3">
                      <v-avatar :color="estadoCuadro(g.estado).color" size="40" rounded="lg">
                        <span class="text-body-2 font-weight-bold text-white">{{ iniciales(g.cuadro_nombre) }}</span>
                      </v-avatar>
                      <div class="flex-grow-1 min-w-0">
                        <div class="d-flex align-center justify-space-between ga-2">
                          <span class="text-body-2 font-weight-bold text-truncate">{{ g.cuadro_nombre }}</span>
                          <v-chip
                            :color="g.sin_llegada ? 'blue-grey' : estadoCuadro(g.estado).color"
                            size="x-small"
                            variant="elevated"
                            label
                            class="font-weight-bold flex-shrink-0"
                          >
                            {{ g.sin_llegada ? 'Sin llegada registrada' : estadoCuadro(g.estado).label }}
                          </v-chip>
                        </div>
                        <div class="text-caption text-medium-emphasis text-truncate">
                          {{ [g.cargo, g.area].filter(Boolean).join(' · ') }}
                        </div>
                        <div class="d-flex align-center flex-wrap ga-3 mt-2 text-caption">
                          <span class="d-flex align-center ga-1">
                            <v-icon icon="mdi-clock-outline" size="14" />
                            <span class="text-capitalize">{{ g.franja_nombre }}</span>
                            <span class="mono">{{ g.hora_inicio }}-{{ g.hora_fin }}</span>
                          </span>
                          <span v-if="g.inicio_real" class="d-flex align-center ga-1 text-success">
                            <v-icon icon="mdi-login" size="14" />
                            {{ hora(g.inicio_real) }}
                          </span>
                          <span v-if="g.incidencias" class="d-flex align-center ga-1 text-warning">
                            <v-icon icon="mdi-alert-outline" size="14" />
                            {{ g.incidencias }}
                          </span>
                        </div>
                        <div class="d-flex ga-1 mt-2">
                          <v-btn
                            v-if="g.telefono"
                            :href="`tel:${g.telefono}`"
                            size="x-small"
                            variant="tonal"
                            prepend-icon="mdi-phone"
                            class="text-none"
                          >
                            {{ g.telefono }}
                          </v-btn>
                          <v-btn
                            size="x-small"
                            variant="text"
                            color="primary"
                            class="text-none"
                            :to="{ name: 'operativo-cuadro', query: { guardia_id: g.id } }"
                          >
                            Gestionar
                          </v-btn>
                        </div>
                      </div>
                    </div>
                  </div>

                  <div
                    v-for="s in cuadros.slots_hoy_sin_cubrir"
                    :key="`slot-${s.franja_id}`"
                    class="mini-card mini-card-error pa-3 d-flex align-center ga-3"
                  >
                    <v-avatar color="error" variant="tonal" size="40" rounded="lg">
                      <v-icon icon="mdi-account-question-outline" />
                    </v-avatar>
                    <div class="min-w-0">
                      <div class="text-body-2 font-weight-bold">Franja sin cubrir</div>
                      <div class="text-caption text-medium-emphasis">
                        <span class="text-capitalize">{{ s.franja_nombre }}</span> · {{ s.horario }}
                        <span v-if="s.cancelada">(guardia cancelada)</span>
                      </div>
                    </div>
                  </div>

                  <div
                    v-if="!cuadros.guardias_hoy.length && !cuadros.slots_hoy_sin_cubrir.length"
                    class="text-center py-6"
                  >
                    <v-icon icon="mdi-account-tie-outline" size="40" color="grey-lighten-1" class="mb-2" />
                    <p class="text-body-2 text-medium-emphasis">
                      {{ cuadros.plan_actual.estado === 'aprobado' ? 'No hay franjas de cuadros para hoy' : 'Sin plan aprobado para este mes' }}
                    </p>
                  </div>
                </div>

                <template v-if="cuadros.proximas_guardias.length || cuadros.proximos_feriados.length">
                  <v-divider class="my-4" />
                  <div class="text-body-2 font-weight-bold mb-2">Próximos 7 días</div>
                  <div class="d-flex flex-column ga-1">
                    <div
                      v-for="p in proximosEventos"
                      :key="p.key"
                      class="d-flex align-center ga-3 py-1"
                    >
                      <div class="fecha-mini" :class="{ 'fecha-feriado': p.feriado }">
                        <span class="text-caption text-uppercase">{{ p.dow }}</span>
                        <span class="text-body-2 font-weight-bold">{{ p.dia }}</span>
                      </div>
                      <div class="min-w-0 flex-grow-1">
                        <div class="text-body-2 text-truncate">{{ p.titulo }}</div>
                        <div class="text-caption text-medium-emphasis text-truncate">{{ p.sub }}</div>
                      </div>
                    </div>
                  </div>
                </template>
              </v-card>
            </v-col>
          </v-row>

          <!-- ===================== TENDENCIA + PLAN MENSUAL ==================== -->
          <v-row dense class="mb-2">
            <v-col cols="12" lg="8">
              <v-card class="pa-sm-5 pa-3 h-100 dash-card">
                <div class="d-flex flex-wrap align-center justify-space-between ga-2 mb-3">
                  <div>
                    <div class="text-subtitle-2 font-weight-bold">Tendencia de los últimos 14 días</div>
                    <div class="text-caption text-medium-emphasis">{{ resumenTendencia }}</div>
                  </div>
                  <v-btn-toggle v-model="serieTendencia" mandatory density="compact" variant="outlined" divided color="primary">
                    <v-btn value="asp" size="small" class="text-none">ASP</v-btn>
                    <v-btn value="cuadros" size="small" class="text-none">Cuadros</v-btn>
                  </v-btn-toggle>
                </div>
                <GraficoTendencia :dias="datos.tendencia" :serie="serieTendencia" :hoy="datos.fecha" />

                <v-divider class="my-4" />
                <div class="text-caption text-medium-emphasis mb-2">Indicadores ASP · últimos 30 días</div>
                <div class="indicadores-grid">
                  <div v-for="ind in indicadoresPeriodo" :key="ind.label" class="indicador-item">
                    <v-icon :icon="ind.icon" size="18" :color="ind.color" />
                    <div class="min-w-0">
                      <div class="text-body-1 font-weight-bold mono">{{ ind.value }}</div>
                      <div class="text-caption text-medium-emphasis">{{ ind.label }}</div>
                    </div>
                  </div>
                </div>
                <div class="text-caption text-medium-emphasis mt-2">
                  Cumplimiento {{ fmtPct(asp.periodo.porcentaje_cumplimiento) }} · ausentismo
                  {{ fmtPct(asp.periodo.porcentaje_ausentismo) }} sobre {{ asp.periodo.cerradas }} guardias cerradas.
                  <template v-if="asp.periodo.pendientes">
                    {{ asp.periodo.pendientes }} {{ asp.periodo.pendientes === 1 ? 'pendiente no incluida' : 'pendientes no incluidas' }}.
                  </template>
                </div>
              </v-card>
            </v-col>

            <v-col cols="12" lg="4">
              <v-card class="pa-sm-5 pa-3 h-100 dash-card">
                <div class="d-flex align-center justify-space-between mb-1">
                  <div class="text-subtitle-2 font-weight-bold">Plan de {{ nombreMes(planActual) }}</div>
                  <v-chip size="x-small" :color="estadoPlan(planActual.estado).color" variant="tonal" label class="font-weight-bold">
                    {{ estadoPlan(planActual.estado).label }}
                  </v-chip>
                </div>
                <div class="text-caption text-medium-emphasis mb-4">
                  {{ planActual.slots_totales }} franjas en el mes · {{ cuadros.cuadros_sin_guardia_mes }} cuadros sin guardia asignada
                </div>

                <div class="mb-3">
                  <div class="d-flex justify-space-between text-body-2 mb-1">
                    <span>Cobertura del plan</span>
                    <span class="font-weight-bold mono">{{ fmtPct(planActual.porcentaje_cobertura) }}</span>
                  </div>
                  <v-progress-linear
                    :model-value="planActual.porcentaje_cobertura || 0"
                    :color="colorPorcentaje(planActual.porcentaje_cobertura)"
                    height="8"
                    rounded
                    aria-label="Cobertura del plan"
                  />
                  <div class="text-caption text-medium-emphasis mt-1">
                    {{ planActual.cubiertos }} cubiertas · {{ planActual.sin_cubrir }} sin cubrir
                  </div>
                </div>

                <div class="mb-3">
                  <div class="d-flex justify-space-between text-body-2 mb-1">
                    <span>Cumplimiento a la fecha</span>
                    <span class="font-weight-bold mono">{{ fmtPct(planActual.porcentaje_cumplimiento) }}</span>
                  </div>
                  <v-progress-linear
                    :model-value="planActual.porcentaje_cumplimiento || 0"
                    :color="colorPorcentaje(planActual.porcentaje_cumplimiento)"
                    height="8"
                    rounded
                    aria-label="Cumplimiento del plan"
                  />
                  <div class="text-caption text-medium-emphasis mt-1">
                    {{ planActual.finalizadas }} finalizadas · {{ planActual.incumplidas }} incumplidas
                  </div>
                  <router-link
                    v-if="planActual.sin_cerrar"
                    class="d-flex align-center ga-1 text-caption text-warning mt-1 enlace-aviso"
                    :to="{ name: 'operativo-cuadro', query: { sin_cerrar: '1', plan_id: String(planActual.id) } }"
                  >
                    <v-icon icon="mdi-alert-outline" size="14" />
                    {{ planActual.sin_cerrar }}
                    {{ planActual.sin_cerrar === 1 ? 'vencida sin cerrar no incluida' : 'vencidas sin cerrar no incluidas' }}
                  </router-link>
                </div>

                <div class="estado-plan-grid mb-4">
                  <div v-for="e in desglosePlan" :key="e.label" class="estado-plan-item">
                    <span class="text-h6 font-weight-bold mono" :class="`text-${e.color}`">{{ e.value }}</span>
                    <span class="text-caption text-medium-emphasis">{{ e.label }}</span>
                  </div>
                </div>

                <v-btn
                  block
                  variant="tonal"
                  color="primary"
                  class="text-none mb-4"
                  :to="planActual.id ? { name: 'plan-cuadro-detalle', params: { id: planActual.id } } : { name: 'planes-cuadro' }"
                >
                  {{ planActual.id ? 'Abrir calendario del plan' : 'Crear plan del mes' }}
                </v-btn>

                <v-divider class="mb-3" />
                <div class="d-flex align-center justify-space-between">
                  <div class="min-w-0">
                    <div class="text-body-2 font-weight-medium">Plan de {{ nombreMes(planSiguiente) }}</div>
                    <div class="text-caption text-medium-emphasis">
                      Empieza en {{ planSiguiente.dias_para_inicio }} {{ planSiguiente.dias_para_inicio === 1 ? 'día' : 'días' }}
                      <template v-if="planSiguiente.estado"> · {{ fmtPct(planSiguiente.porcentaje_cobertura) }} cubierto</template>
                    </div>
                  </div>
                  <v-chip
                    size="x-small"
                    :color="estadoPlan(planSiguiente.estado).color"
                    variant="tonal"
                    label
                    class="font-weight-bold"
                    :to="planSiguiente.id ? { name: 'plan-cuadro-detalle', params: { id: planSiguiente.id } } : { name: 'planes-cuadro' }"
                  >
                    {{ estadoPlan(planSiguiente.estado).label }}
                  </v-chip>
                </div>
              </v-card>
            </v-col>
          </v-row>

          <!-- ============================ RANKINGS ============================ -->
          <v-row dense class="mb-2">
            <v-col v-for="r in rankings" :key="r.titulo" cols="12" md="4">
              <v-card class="pa-sm-5 pa-3 h-100 dash-card">
                <div class="text-subtitle-2 font-weight-bold">{{ r.titulo }}</div>
                <div class="text-caption text-medium-emphasis mb-3">{{ r.sub }}</div>
                <div v-if="!r.items.length" class="d-flex align-center ga-2 text-body-2 text-medium-emphasis py-4">
                  <v-icon icon="mdi-check-circle-outline" color="success" size="18" />
                  {{ r.vacio }}
                </div>
                <div v-else class="d-flex flex-column ga-3">
                  <div v-for="(item, idx) in r.items" :key="item.id">
                    <div class="d-flex align-center justify-space-between ga-2 mb-1">
                      <div class="d-flex align-center ga-2 min-w-0">
                        <span class="ranking-pos">{{ idx + 1 }}</span>
                        <span class="text-body-2 text-truncate">{{ item.nombre }}</span>
                      </div>
                      <span class="text-body-2 font-weight-bold mono" :class="r.colorValor(item)">{{ r.valor(item) }}</span>
                    </div>
                    <v-progress-linear
                      :model-value="r.barra(item)"
                      :color="r.colorBarra(item)"
                      height="4"
                      rounded
                      bg-color="grey-lighten-2"
                      :aria-label="`${item.nombre}: ${r.valor(item)}`"
                    />
                    <div class="text-caption text-medium-emphasis mt-1">{{ item.detalle }}</div>
                  </div>
                </div>
              </v-card>
            </v-col>
          </v-row>

          <!-- ================== INCIDENCIAS Y NOVEDADES RECIENTES ================= -->
          <v-row dense>
            <v-col cols="12" md="6">
              <v-card class="pa-sm-5 pa-3 h-100 dash-card">
                <div class="d-flex align-center justify-space-between mb-3">
                  <div>
                    <div class="text-subtitle-2 font-weight-bold">Incidencias de cuadros en seguimiento</div>
                    <div class="text-caption text-medium-emphasis">
                      {{ cuadros.incidencias_periodo }} registradas en 30 días · {{ cuadros.incidencias_seguimiento_total }} pendientes de seguimiento
                    </div>
                  </div>
                  <v-btn
                    variant="text"
                    size="small"
                    color="primary"
                    class="text-none"
                    :to="{ name: 'incidencias-cuadro', query: { seguimiento: '1' } }"
                  >
                    Ver todas
                  </v-btn>
                </div>
                <div class="d-flex flex-wrap ga-1 mb-3">
                  <v-chip
                    v-for="s in SEVERIDADES"
                    :key="s.value"
                    size="x-small"
                    :color="s.color"
                    variant="tonal"
                    label
                  >
                    {{ s.title }}: {{ cuadros.incidencias_periodo_por_severidad[s.value] || 0 }}
                  </v-chip>
                </div>
                <div v-if="!cuadros.incidencias_seguimiento.length" class="d-flex align-center ga-2 text-body-2 text-medium-emphasis py-4">
                  <v-icon icon="mdi-check-circle-outline" color="success" size="18" />
                  No hay incidencias pendientes de seguimiento
                </div>
                <div v-else class="d-flex flex-column ga-2">
                  <div v-for="i in cuadros.incidencias_seguimiento" :key="i.id" class="evento-item">
                    <span class="evento-barra" :class="`bg-${severidadColor(i.severidad)}`" />
                    <div class="min-w-0 flex-grow-1">
                      <div class="d-flex align-center justify-space-between ga-2">
                        <span class="text-body-2 font-weight-medium text-truncate">{{ i.cuadro_nombre }}</span>
                        <v-chip size="x-small" :color="severidadColor(i.severidad)" variant="tonal" label>
                          {{ severidadLabel(i.severidad) }}
                        </v-chip>
                      </div>
                      <div class="text-caption text-medium-emphasis text-truncate-2">{{ i.descripcion }}</div>
                      <div class="d-flex align-center justify-space-between flex-wrap ga-2 mt-1">
                        <span class="text-caption text-disabled">
                          {{ tipoLabel(i.tipo) }} · {{ fechaRelativa(i.fecha_hora) }}
                        </span>
                        <v-btn
                          size="x-small"
                          variant="tonal"
                          color="success"
                          class="text-none"
                          prepend-icon="mdi-check"
                          @click="abrirAtendida(i)"
                        >
                          Marcar como atendida
                        </v-btn>
                      </div>
                    </div>
                  </div>
                </div>
              </v-card>
            </v-col>

            <v-col cols="12" md="6">
              <v-card class="pa-sm-5 pa-3 h-100 dash-card">
                <div class="d-flex align-center justify-space-between mb-3">
                  <div>
                    <div class="text-subtitle-2 font-weight-bold">Novedades graves de ASP</div>
                    <div class="text-caption text-medium-emphasis">Severidad alta o crítica · últimos 7 días</div>
                  </div>
                  <v-btn variant="text" size="small" color="primary" class="text-none" :to="{ name: 'reportes' }">
                    Reportes
                  </v-btn>
                </div>
                <div v-if="!asp.novedades_graves.length" class="d-flex align-center ga-2 text-body-2 text-medium-emphasis py-4">
                  <v-icon icon="mdi-check-circle-outline" color="success" size="18" />
                  Sin novedades graves en la última semana
                </div>
                <div v-else class="d-flex flex-column ga-2">
                  <button
                    v-for="n in asp.novedades_graves"
                    :key="n.id"
                    type="button"
                    class="evento-item evento-clickable text-left sgp-focus-ring"
                    @click="router.push({ name: 'guardias', query: { detalle: n.guardia_id } })"
                  >
                    <span class="evento-barra" :class="`bg-${severidadColor(n.severidad)}`" />
                    <div class="min-w-0 flex-grow-1">
                      <div class="d-flex align-center justify-space-between ga-2">
                        <span class="text-body-2 font-weight-medium text-truncate">{{ n.posta_nombre }}</span>
                        <v-chip size="x-small" :color="severidadColor(n.severidad)" variant="tonal" label>
                          {{ severidadLabel(n.severidad) }}
                        </v-chip>
                      </div>
                      <div class="text-caption text-medium-emphasis text-truncate-2">{{ n.descripcion }}</div>
                      <div class="text-caption text-disabled mt-1">
                        {{ n.asp_nombre }} · {{ fechaRelativa(n.fecha_hora) }}
                      </div>
                    </div>
                  </button>
                </div>
              </v-card>
            </v-col>
          </v-row>
        </div>
      </Transition>
    </div>

    <MarcarAtendidaDialog
      v-model="dialogAtendida"
      :incidencia="incidenciaAtendida"
      @saved="cargar({ silencioso: true })"
    />
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useDisplay } from 'vuetify'
import { dashboardApi } from '../api/dashboard'
import { normalizeApiError } from '../utils/error'
import { SEVERIDADES, severidadColor, severidadLabel, tipoLabel } from '../utils/incidencia'
import SkeletonDashboard from '../components/SkeletonDashboard.vue'
import GraficoTendencia from '../components/GraficoTendencia.vue'
import MarcarAtendidaDialog from '../components/MarcarAtendidaDialog.vue'

const router = useRouter()
const { mobile } = useDisplay()

const INTERVALO_MS = 60_000
const LIMITE_ALERTAS = 5
const LIMITE_ASP = 8
const CLAVE_AUTO = 'sgp.dashboard.auto'

const cargando = ref(true)
const refrescando = ref(false)
const error = ref('')
const datos = ref(null)
const actualizadoEn = ref('')
const autoRefresco = ref(localStorage.getItem(CLAVE_AUTO) !== '0')
const verTodasAlertas = ref(false)
const verTodasAsp = ref(false)
const verTodaDotacion = ref(false)
const LIMITE_DOTACION = computed(() => (mobile.value ? 3 : 6))
const filtroAsp = ref('todas')
const serieTendencia = ref('asp')
const seccionDotacion = ref(null)
const resaltarDotacion = ref(false)
const dialogAtendida = ref(false)
const incidenciaAtendida = ref(null)
let temporizador = null
let temporizadorResalte = null

// ------------------------------------------------------------------ catálogos
const ICONO_NIVEL = {
  error: 'mdi-alert-octagon-outline',
  warning: 'mdi-alert-outline',
  info: 'mdi-information-outline',
}
const MODULO_LABEL = { asp: 'ASP', cuadros: 'Cuadros', general: 'General' }

const ESTADOS_ASP = {
  planificada: { label: 'Planificada', color: 'blue' },
  activa: { label: 'Activa', color: 'success' },
  finalizada: { label: 'Finalizada', color: 'grey' },
  ausente: { label: 'Ausente', color: 'warning' },
  cancelada: { label: 'Cancelada', color: 'error' },
}
const ESTADOS_CUADRO = {
  planificada: { label: 'Planificada', color: 'blue' },
  activa: { label: 'Activa', color: 'success' },
  finalizada: { label: 'Finalizada', color: 'grey' },
  incumplida: { label: 'Incumplida', color: 'error' },
  cancelada: { label: 'Cancelada', color: 'error' },
}
const ESTADOS_PLAN = {
  borrador: { label: 'Borrador', color: 'grey' },
  pendiente_aprobacion: { label: 'Pendiente', color: 'warning' },
  aprobado: { label: 'Aprobado', color: 'success' },
  rechazado: { label: 'Rechazado', color: 'error' },
}
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

const estadoAsp = (e) => ESTADOS_ASP[e] || { label: e, color: 'grey' }
const estadoCuadro = (e) => ESTADOS_CUADRO[e] || { label: e, color: 'grey' }
const estadoPlan = (e) => (e ? ESTADOS_PLAN[e] || { label: e, color: 'grey' } : { label: 'Sin crear', color: 'error' })

// ------------------------------------------------------------------ formato
const fmtHora = new Intl.DateTimeFormat('es', { hour: '2-digit', minute: '2-digit', hour12: false })
const fmtDow = new Intl.DateTimeFormat('es', { weekday: 'short' })

function parseFecha(ymd) {
  const [y, m, d] = String(ymd).slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d)
}

function parseFechaHora(valor) {
  // El backend envía fechas locales sin zona: se interpretan como hora local.
  return new Date(String(valor).replace(' ', 'T'))
}

function hora(valor) {
  return fmtHora.format(parseFechaHora(valor))
}

function fechaRelativa(valor) {
  const d = parseFechaHora(valor)
  const diffMin = Math.round((Date.now() - d.getTime()) / 60000)
  if (diffMin >= 0 && diffMin < 60) return `hace ${Math.max(1, diffMin)} min`
  if (diffMin >= 0 && diffMin < 60 * 24) return `hace ${Math.round(diffMin / 60)} h`
  const dias = Math.round(diffMin / (60 * 24))
  if (dias >= 0 && dias <= 30) return `hace ${dias} ${dias === 1 ? 'día' : 'días'}`
  return d.toLocaleDateString('es', { day: 'numeric', month: 'short', year: 'numeric' })
}

function fmtPct(v) {
  return v == null ? '—' : `${Number(v).toFixed(v % 1 ? 1 : 0)}%`
}

function colorPorcentaje(v) {
  if (v == null) return 'grey'
  if (v >= 90) return 'success'
  if (v >= 70) return 'warning'
  return 'error'
}

function iniciales(nombre) {
  return String(nombre || '')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join('')
}

function nombreMes(plan) {
  return plan ? `${MESES[plan.mes - 1]} ${plan.anio}` : ''
}

// ------------------------------------------------------------------ derivados
const asp = computed(() => datos.value?.asp)
const cuadros = computed(() => datos.value?.cuadros)
const planActual = computed(() => cuadros.value?.plan_actual)
const planSiguiente = computed(() => cuadros.value?.plan_siguiente)


const alertas = computed(() => datos.value?.alertas || [])
const alertasVisibles = computed(() =>
  verTodasAlertas.value ? alertas.value : alertas.value.slice(0, LIMITE_ALERTAS),
)
const conteoAlertas = computed(() => {
  const c = { error: 0, warning: 0, info: 0 }
  for (const a of alertas.value) c[a.nivel] += 1
  return c
})

const pctPresentes = computed(() =>
  asp.value?.hoy_total ? Math.round((asp.value.hoy_presentes / asp.value.hoy_total) * 100) : 0,
)

const kpis = computed(() => {
  const a = asp.value
  const c = cuadros.value
  const p = a.periodo
  const pa = c.plan_actual
  const cuadroHoy = c.guardias_hoy[0]
  return [
    {
      label: 'Guardias ASP hoy',
      value: a.hoy_total ? `${a.hoy_presentes}/${a.hoy_total}` : '0',
      sub: a.hoy_sin_llegada ? `${a.hoy_sin_llegada} sin llegada registrada` : 'presentes / programadas',
      icon: 'mdi-shield-check-outline',
      color: 'primary',
      to: { name: 'guardias', query: { fecha: datos.value.fecha } },
    },
    {
      label: 'Cumplimiento ASP',
      value: fmtPct(p.porcentaje_cumplimiento),
      sub: `30 días · ${p.ausentes} ausencias · ${p.pendientes} sin cerrar no incluidas`,
      icon: 'mdi-chart-donut',
      color: colorPorcentaje(p.porcentaje_cumplimiento),
      valueClass: `text-${colorPorcentaje(p.porcentaje_cumplimiento)}`,
      to: { name: 'reportes' },
    },
    {
      label: 'ASP activos',
      value: a.asp_activos,
      sub: `${a.postas_activas} postas · ${a.turnos_activos} turnos activos`,
      icon: 'mdi-account-group-outline',
      color: 'primary',
      to: { name: 'asp' },
    },
    {
      label: 'Cuadro de guardia',
      value: c.guardias_hoy.length || (c.feriado_hoy ? 'Feriado' : '—'),
      sub: cuadroHoy ? cuadroHoy.cuadro_nombre : c.slots_hoy_sin_cubrir.length ? 'Franja sin cubrir' : 'Sin franjas hoy',
      icon: 'mdi-account-tie-outline',
      color: c.slots_hoy_sin_cubrir.length ? 'error' : 'accent',
      to: { name: 'operativo-cuadro', query: { periodo: 'hoy' } },
    },
    {
      label: `Plan ${MESES[pa.mes - 1]}`,
      value: fmtPct(pa.porcentaje_cobertura),
      sub: `${estadoPlan(pa.estado).label} · cumplimiento ${fmtPct(pa.porcentaje_cumplimiento)}${pa.sin_cerrar ? ` · ${pa.sin_cerrar} sin cerrar` : ''}`,
      icon: 'mdi-calendar-month-outline',
      color: pa.estado === 'aprobado' ? colorPorcentaje(pa.porcentaje_cobertura) : 'error',
      to: pa.id ? { name: 'plan-cuadro-detalle', params: { id: pa.id } } : { name: 'planes-cuadro' },
    },
    {
      label: 'Incidencias cuadros',
      value: c.incidencias_periodo,
      sub: `30 días · ${c.incidencias_seguimiento_total} pendientes de seguimiento`,
      icon: 'mdi-clipboard-alert-outline',
      color: c.incidencias_seguimiento_total ? 'warning' : 'success',
      to: { name: 'incidencias-cuadro' },
    },
  ]
})

const filtrosAsp = computed(() => {
  const g = asp.value.guardias_hoy
  const cuenta = (fn) => g.filter(fn).length
  return [
    { value: 'todas', label: 'Todas', count: g.length },
    { value: 'sin_llegada', label: 'Sin llegada', count: cuenta((x) => x.sin_llegada) },
    { value: 'activa', label: 'Activas', count: cuenta((x) => x.estado === 'activa') },
    { value: 'planificada', label: 'Planificadas', count: cuenta((x) => x.estado === 'planificada') },
    { value: 'finalizada', label: 'Finalizadas', count: cuenta((x) => x.estado === 'finalizada') },
    { value: 'ausente', label: 'Ausentes', count: cuenta((x) => x.estado === 'ausente') },
  ]
})

const guardiasAspFiltradasTodas = computed(() => {
  const g = asp.value.guardias_hoy
  if (filtroAsp.value === 'todas') return g
  if (filtroAsp.value === 'sin_llegada') return g.filter((x) => x.sin_llegada)
  return g.filter((x) => x.estado === filtroAsp.value)
})
const guardiasAspFiltradas = computed(() =>
  verTodasAsp.value ? guardiasAspFiltradasTodas.value : guardiasAspFiltradasTodas.value.slice(0, LIMITE_ASP),
)
const guardiasAspOcultas = computed(() => guardiasAspFiltradasTodas.value.length - guardiasAspFiltradas.value.length)

const dotacionVisible = computed(() =>
  verTodaDotacion.value ? asp.value.dotacion_incompleta : asp.value.dotacion_incompleta.slice(0, LIMITE_DOTACION.value),
)

const proximosEventos = computed(() => {
  const eventos = []
  for (const g of cuadros.value.proximas_guardias) {
    const d = parseFecha(g.fecha)
    eventos.push({
      key: `g-${g.id}`,
      orden: `${g.fecha}-1-${g.hora_inicio}`,
      dow: fmtDow.format(d).replace('.', ''),
      dia: d.getDate(),
      titulo: g.cuadro_nombre,
      sub: `Guardia ${g.franja_nombre} · ${g.hora_inicio}${g.telefono ? ` · ${g.telefono}` : ''}`,
    })
  }
  for (const f of cuadros.value.proximos_feriados) {
    const d = parseFecha(f.fecha)
    eventos.push({
      key: `f-${f.fecha}`,
      orden: `${f.fecha}-0`,
      feriado: true,
      dow: fmtDow.format(d).replace('.', ''),
      dia: d.getDate(),
      titulo: f.descripcion,
      sub: `Feriado · en ${f.dias_restantes} ${f.dias_restantes === 1 ? 'día' : 'días'}`,
    })
  }
  return eventos.sort((a, b) => a.orden.localeCompare(b.orden)).slice(0, 5)
})

const indicadoresPeriodo = computed(() => {
  const p = asp.value.periodo
  const fmtNum = new Intl.NumberFormat('es', { maximumFractionDigits: 1 })
  return [
    { label: 'Guardias realizadas', value: p.finalizadas, icon: 'mdi-check-decagram-outline', color: 'success' },
    { label: 'Horas trabajadas', value: fmtNum.format(p.horas_trabajadas), icon: 'mdi-timer-outline', color: 'primary' },
    {
      label: 'Ausencias sin justificar',
      value: p.ausencias_injustificadas,
      icon: 'mdi-account-off-outline',
      color: 'warning',
    },
    {
      label: 'Tardanza promedio',
      value: p.tardanza_promedio != null ? `${fmtNum.format(p.tardanza_promedio)} min` : '—',
      icon: 'mdi-clock-alert-outline',
      color: 'error',
    },
  ]
})

const desglosePlan = computed(() => {
  const p = planActual.value
  return [
    { label: 'Finalizadas', value: p.finalizadas, color: 'success' },
    { label: 'Próximas', value: p.proximas, color: 'primary' },
    { label: 'Sin cerrar', value: p.sin_cerrar, color: p.sin_cerrar ? 'warning' : 'grey' },
    { label: 'Incumplidas', value: p.incumplidas, color: 'error' },
    { label: 'Canceladas', value: p.canceladas, color: 'grey' },
  ]
})

const resumenTendencia = computed(() => {
  const dias = datos.value.tendencia
  const suma = (k) => dias.reduce((s, d) => s + (d[k] || 0), 0)
  if (serieTendencia.value === 'asp') {
    const fin = suma('asp_finalizadas')
    const aus = suma('asp_ausentes')
    return `${fin} finalizadas · ${aus} ausencias · cumplimiento ${fmtPct(fin + aus ? Math.round((fin / (fin + aus)) * 1000) / 10 : null)}`
  }
  const fin = suma('cuadros_finalizadas')
  const inc = suma('cuadros_incumplidas')
  return `${fin} finalizadas · ${inc} incumplidas · cumplimiento ${fmtPct(fin + inc ? Math.round((fin / (fin + inc)) * 1000) / 10 : null)}`
})

const rankings = computed(() => {
  const maxAus = Math.max(1, ...asp.value.asp_mas_ausencias.map((i) => i.valor))
  const maxInc = Math.max(1, ...cuadros.value.cuadros_mas_incumplimientos.map((i) => i.valor))
  return [
    {
      titulo: 'Postas con menor cumplimiento',
      sub: 'Guardias finalizadas frente a ausencias · 30 días',
      vacio: 'Ninguna posta con ausencias en el periodo',
      items: asp.value.postas_menor_cumplimiento,
      valor: (i) => fmtPct(i.valor),
      barra: (i) => i.valor,
      colorBarra: (i) => colorPorcentaje(i.valor),
      colorValor: (i) => `text-${colorPorcentaje(i.valor)}`,
    },
    {
      titulo: 'ASP con más ausencias',
      sub: 'Últimos 30 días',
      vacio: 'Sin ausencias registradas',
      items: asp.value.asp_mas_ausencias,
      valor: (i) => i.valor,
      barra: (i) => (i.valor / maxAus) * 100,
      colorBarra: () => 'warning',
      colorValor: () => 'text-warning',
    },
    {
      titulo: 'Cuadros con más incumplimientos',
      sub: 'Últimos 90 días · solo planes aprobados',
      vacio: 'Sin incumplimientos registrados',
      items: cuadros.value.cuadros_mas_incumplimientos,
      valor: (i) => i.valor,
      barra: (i) => (i.valor / maxInc) * 100,
      colorBarra: () => 'error',
      colorValor: () => 'text-error',
    },
  ]
})

// ------------------------------------------------------------------ acciones
function irAlerta(a) {
  if (a.ancla) return irAncla(a.ancla)
  if (!a.ruta) return
  router.push({ name: a.ruta, params: a.params || {}, query: a.query || {} })
}

async function irAncla(ancla) {
  if (ancla === 'dotacion-incompleta') {
    verTodaDotacion.value = true
    await nextTick()
    const el = seccionDotacion.value || document.getElementById(ancla)
    el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    resaltarDotacion.value = true
    clearTimeout(temporizadorResalte)
    temporizadorResalte = setTimeout(() => (resaltarDotacion.value = false), 1600)
  }
}

function motivoDotacion(d) {
  const n = d.por_planificar
  return `Falta${n === 1 ? '' : 'n'} ${n} por planificar`
}

function planificarTurno(d) {
  router.push({ name: 'guardias', query: { fecha: datos.value.fecha, planificar: String(d.turno_id) } })
}

function abrirAtendida(i) {
  incidenciaAtendida.value = i
  dialogAtendida.value = true
}

async function cargar({ silencioso = false } = {}) {
  if (silencioso) refrescando.value = true
  else cargando.value = true
  try {
    const { data } = await dashboardApi.resumen()
    datos.value = data
    actualizadoEn.value = fmtHora.format(new Date())
    error.value = ''
  } catch (e) {
    error.value = normalizeApiError(e, 'Error al cargar los datos del panel principal')
  } finally {
    cargando.value = false
    refrescando.value = false
  }
}

function programarRefresco() {
  clearInterval(temporizador)
  temporizador = null
  if (!autoRefresco.value) return
  temporizador = setInterval(() => {
    if (document.visibilityState === 'visible' && !refrescando.value) cargar({ silencioso: true })
  }, INTERVALO_MS)
}

function alVolverVisible() {
  if (document.visibilityState === 'visible' && autoRefresco.value && datos.value) {
    cargar({ silencioso: true })
  }
}

watch(autoRefresco, (v) => {
  localStorage.setItem(CLAVE_AUTO, v ? '1' : '0')
  programarRefresco()
})

watch(filtroAsp, () => {
  verTodasAsp.value = false
})

onMounted(() => {
  cargar()
  programarRefresco()
  document.addEventListener('visibilitychange', alVolverVisible)
})

onBeforeUnmount(() => {
  clearInterval(temporizador)
  clearTimeout(temporizadorResalte)
  document.removeEventListener('visibilitychange', alVolverVisible)
})
</script>

<style scoped>
.dashboard {
  width: 100%;
}

.dash-card,
.kpi-card {
  border: 1px solid rgba(var(--v-border-color), 0.08);
}

.kpi-card {
  min-height: 8.25rem;
  transition: box-shadow 0.2s, transform 0.2s;
}

.kpi-clickable:hover {
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.07);
  transform: translateY(-1px);
}

.kpi-label {
  line-height: 1.2;
  min-width: 0;
  overflow-wrap: anywhere;
}

.mono {
  font-variant-numeric: tabular-nums;
}

.min-w-0 {
  min-width: 0;
}

.text-truncate-2 {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.auto-switch :deep(.v-label) {
  font-size: 0.8rem;
}

.bg-success-soft {
  background: rgba(var(--v-theme-success), 0.08);
}

/* Alertas */
.alertas-lista {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.alerta-item {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  width: 100%;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: rgb(var(--v-theme-surface));
  cursor: pointer;
  transition: background 0.15s;
  font: inherit;
  color: inherit;
}

.alerta-item:disabled {
  cursor: default;
}

.alerta-error {
  background: rgba(var(--v-theme-error), 0.06);
  border-color: rgba(var(--v-theme-error), 0.18);
}

.alerta-warning {
  background: rgba(var(--v-theme-warning), 0.06);
  border-color: rgba(var(--v-theme-warning), 0.18);
}

.alerta-info {
  background: rgba(var(--v-theme-info), 0.05);
  border-color: rgba(var(--v-theme-info), 0.14);
}

.alerta-item:not(:disabled):hover {
  filter: brightness(0.97);
}

/* Tarjetas pequeñas */
.mini-card {
  border: 1px solid rgba(var(--v-border-color), 0.12);
  border-radius: 12px;
  background: rgb(var(--v-theme-surface));
  width: 100%;
  font: inherit;
  color: inherit;
}

button.mini-card {
  cursor: pointer;
}

.mini-card-error {
  border-color: rgba(var(--v-theme-error), 0.35);
  background: rgba(var(--v-theme-error), 0.04);
}

.tabla-hoy th {
  font-size: 0.75rem !important;
  font-weight: 700 !important;
  color: rgba(var(--v-theme-on-surface), 0.6) !important;
}

/* Dotación */
.dotacion-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr));
  gap: 8px;
}

.dotacion-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 10px;
  background: rgba(var(--v-theme-warning), 0.05);
  border: 1px solid rgba(var(--v-theme-warning), 0.15);
}

/* Próximos */
.fecha-mini {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 2.75rem;
  min-width: 2.75rem;
  padding: 4px 0;
  border-radius: 8px;
  background: rgba(var(--v-theme-primary), 0.08);
  color: rgb(var(--v-theme-primary));
  line-height: 1.1;
}

.fecha-feriado {
  background: rgba(var(--v-theme-accent), 0.1);
  color: rgb(var(--v-theme-accent));
}

/* Plan */
.estado-plan-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
}

.estado-plan-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 8px 4px;
  border-radius: 10px;
  background: rgba(var(--v-theme-on-surface), 0.03);
  text-align: center;
}

/* Indicadores */
.indicadores-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

@media (min-width: 960px) {
  .indicadores-grid {
    grid-template-columns: repeat(4, 1fr);
  }
}

.indicador-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(var(--v-theme-on-surface), 0.03);
}

/* Rankings */
.ranking-pos {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.4rem;
  height: 1.4rem;
  min-width: 1.4rem;
  border-radius: 6px;
  font-size: 0.7rem;
  font-weight: 700;
  background: rgba(var(--v-theme-on-surface), 0.06);
}

/* Eventos (incidencias / novedades) */
.evento-item {
  display: flex;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid rgba(var(--v-border-color), 0.1);
  background: rgb(var(--v-theme-surface));
  width: 100%;
  font: inherit;
  color: inherit;
}

.evento-clickable {
  cursor: pointer;
}

.evento-clickable:hover {
  background: rgba(var(--v-theme-on-surface), 0.03);
}

.evento-barra {
  width: 4px;
  min-width: 4px;
  border-radius: 4px;
  align-self: stretch;
}

@media (prefers-reduced-motion: reduce) {
  .kpi-card {
    transition: none;
  }
}

.seccion-ancla {
  scroll-margin-top: 80px;
}

.dotacion-grid {
  border-radius: 10px;
  transition: box-shadow 0.3s;
}

.dotacion-resaltada {
  box-shadow: 0 0 0 3px rgba(var(--v-theme-warning), 0.45);
}

.enlace-aviso {
  text-decoration: none;
}

.enlace-aviso:hover {
  text-decoration: underline;
}
</style>
