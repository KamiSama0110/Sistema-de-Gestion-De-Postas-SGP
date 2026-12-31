import api from './index'

export const dashboardApi = {
  resumen() {
    return api.get('/dashboard/resumen')
  },
}
