import type { App } from 'vue'

// H5 renders <button> as a custom uni-button without native keyboard activation.
export function installWebButtons(app: App) {
  app.mixin({
    mounted() {
      const button = this.$el
      if (button?.tagName !== 'UNI-BUTTON') return
      if (!button.hasAttribute('tabindex')) button.tabIndex = 0
      if (!button.hasAttribute('role')) button.setAttribute('role', 'button')
    },
  })
  document.addEventListener('keydown', event => {
    if (!(event.target instanceof HTMLElement) || event.target.tagName !== 'UNI-BUTTON'
      || !['Enter', ' '].includes(event.key)) return
    if (event.isComposing || event.keyCode === 229) {
      event.stopPropagation()
      return
    }
    if (event.repeat || event.target.matches('[disabled], [aria-disabled="true"]')) {
      event.preventDefault()
      event.stopPropagation()
    }
  }, true)
  document.addEventListener('keydown', event => {
    if (event.defaultPrevented || !(event.target instanceof HTMLElement)
      || event.target.tagName !== 'UNI-BUTTON' || !['Enter', ' '].includes(event.key)) return
    event.preventDefault()
    event.target.click()
  })
}
