<template>
  <div role="status" aria-busy="true" aria-live="polite">
    <span class="d-sr-only">Cargando panel principal…</span>

    <v-card rounded="lg" class="mb-4 pa-sm-5 pa-3">
      <v-skeleton-loader type="text" width="160" class="mb-2" />
      <v-skeleton-loader type="list-item-two-line" />
      <v-skeleton-loader type="list-item-two-line" />
    </v-card>

    <v-row dense class="mb-2">
      <v-col v-for="i in 6" :key="i" cols="6" sm="4" lg="2">
        <v-card rounded="lg" class="pa-4" style="min-height: 8.25rem">
          <v-skeleton-loader type="list-item-avatar-two-line" class="skeleton-dash-card" />
        </v-card>
      </v-col>
    </v-row>

    <v-row dense class="mb-2">
      <v-col cols="12" lg="8">
        <v-card rounded="lg" class="pa-sm-5 pa-3 h-100">
          <v-skeleton-loader type="text" width="180" class="mb-2" />
          <SkeletonList :filas="5" :avatar="false" />
        </v-card>
      </v-col>
      <v-col cols="12" lg="4">
        <v-card rounded="lg" class="pa-sm-5 pa-3 h-100">
          <v-skeleton-loader type="text" width="160" class="mb-2" />
          <v-skeleton-loader type="list-item-avatar-three-line" />
          <v-skeleton-loader type="list-item-two-line" />
        </v-card>
      </v-col>
    </v-row>

    <v-row dense>
      <v-col cols="12" lg="8">
        <v-card rounded="lg" class="pa-sm-5 pa-3">
          <v-skeleton-loader type="image" height="180" />
        </v-card>
      </v-col>
      <v-col cols="12" lg="4">
        <v-card rounded="lg" class="pa-sm-5 pa-3">
          <v-skeleton-loader type="paragraph" />
          <v-skeleton-loader type="paragraph" />
        </v-card>
      </v-col>
    </v-row>
  </div>
</template>

<script setup>
import SkeletonList from './SkeletonList.vue'
</script>
