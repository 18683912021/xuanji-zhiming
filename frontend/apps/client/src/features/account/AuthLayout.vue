<script setup lang="ts">
import { dismissDropdown } from '../../shared/dropdown'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import ActionConfirmation from '../../components/ActionConfirmation.vue'
import SceneImage from '../../components/SceneImage.vue'
import { scenes } from '../../shared/artwork'
import { back, destination } from '../../shared/navigation'
import { headerInsets, useVisibleViewport, wechatTextSize } from '../../shared/visibleViewport'

defineProps<{ title: string; description?: string }>()
const { keyboardBottom } = useVisibleViewport()
const textSize = wechatTextSize()
const { statusPadding, capsulePadding } = headerInsets()
const authSceneStyle = { '--auth-tail-image': `url(${scenes.auth.mobile})` }
</script>

<template>
  <view class="auth-shell" @tap="dismissDropdown" :class="{ 'above-keyboard': keyboardBottom }" :style="{ '--keyboard-bottom': keyboardBottom, '--reader-unit': textSize }">
    <view class="auth-scene" aria-hidden="true">
      <!-- #ifdef H5 -->
      <view class="auth-tail" :style="authSceneStyle" />
      <!-- #endif -->
      <!-- #ifdef MP-WEIXIN -->
      <view class="auth-tail"><image :src="scenes.auth.miniProgram" mode="scaleToFill" /></view>
      <!-- #endif -->
      <view class="auth-sky"><SceneImage scene="auth" /></view>
    </view>
    <!-- #ifdef H5 -->
    <view class="auth-header brand-bar">
      <view class="auth-header-inner">
        <NavLink class="auth-brand" :to="destination('home')" mode="reLaunch">
          <AppIcon name="seal" class="auth-brand-seal brand-seal" />
          <text class="brand-lettering">命盘说-万象有解</text>
        </NavLink>
        <NavLink class="auth-home bar-control" :to="destination('home')" mode="reLaunch">首页</NavLink>
      </view>
    </view>
    <!-- #endif -->
    <!-- #ifdef MP-WEIXIN -->
    <view class="auth-mobile-header" :style="{ paddingTop: statusPadding }">
      <view class="auth-mobile-bar" :style="{ paddingRight: capsulePadding }">
        <button class="page-return" aria-label="返回上一页" @tap="back(destination('home'), 'history')"><view class="page-return-mark" /></button>
        <text class="page-title" role="heading" aria-level="1">{{ title }}</text>
      </view>
    </view>
    <!-- #endif -->
    <view class="auth-stage">
      <view class="auth-card">
        <view class="auth-card-heading">
          <view class="auth-card-ornament" aria-hidden="true"><text>✦</text></view>
          <!-- #ifdef H5 -->
          <text class="auth-title content-title" role="heading" aria-level="1">{{ title }}</text>
          <!-- #endif -->
          <text v-if="description" class="auth-description">{{ description }}</text>
        </view>
        <slot />
      </view>
    </view>
    <ActionConfirmation />
  </view>
</template>

<style scoped>
.auth-shell {
  --auth-header-height: 74px;
  position: relative;
  min-height: 100vh;
  color: #f0eaf6;
  background: #100b1c;
}
.auth-scene {
  position: fixed;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
  background: #100b1c;
}
.auth-sky {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.auth-tail { display: none; }
.auth-header {
  --bar-base: linear-gradient(180deg, #2b2034eb, #171020d9 55%, #100b16e3);
  padding-top: var(--auth-header-top);
}
.auth-header-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: min(100% - 88px, 1520px);
  min-height: var(--auth-header-height);
  margin: 0 auto;
  padding-right: var(--auth-header-reserve);
}
.auth-brand {
  display: inline-flex;
  align-items: center;
  gap: 13px;
  color: #f0ca7b;
  font: 650 clamp(23px, 2.25vw, 35px) / 1 var(--serif);
  letter-spacing: .07em;
}
.app-icon.auth-brand-seal {
  width: clamp(34px, 3.4vw, 48px);
  height: clamp(34px, 3.4vw, 48px);
}
.auth-home {
  display: inline-flex;
  justify-content: center;
  gap: 10px;
  align-items: center;
  min-height: 41px;
  padding: 6px 15px;
  font: 500 15px / 1.35 var(--serif);
}
.auth-stage {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(365px, 438px);
  align-items: center;
  min-height: calc(100vh - var(--auth-header-height) - var(--auth-header-top) - 1px);
  width: min(100% - 112px, 1360px);
  margin: 0 auto;
  padding: clamp(34px, 4.1vw, 72px) clamp(18px, 3vw, 54px) clamp(36px, 4.4vw, 78px) 0;
}
.auth-card {
  position: relative;
  grid-column: 2;
  width: 100%;
  padding: clamp(27px, 3.1vw, 43px);
  border: 1px solid #e1b37497;
  border-radius: 18px;
  background-color: #171021b8;
  box-shadow:
    0 20px 38px -21px #07040cee,
    0 3px 0 -1px #432a25a1,
    inset 0 1px #fce2b342,
    inset 0 0 15px #edb77512;
}
.auth-card::before {
  position: absolute;
  inset: 6px;
  border: 1px solid #e6bc792e;
  border-radius: 13px;
  pointer-events: none;
  content: '';
}
.auth-card::after {
  position: absolute;
  inset: 9px;
  border-radius: 10px;
  pointer-events: none;
  content: '';
  background:
    linear-gradient(90deg, #f4cf7c, transparent) left top / 42px 1px no-repeat,
    linear-gradient(#f4cf7c, transparent) left top / 1px 42px no-repeat,
    linear-gradient(270deg, #deb269, transparent) right bottom / 42px 1px no-repeat,
    linear-gradient(0deg, #deb269, transparent) right bottom / 1px 42px no-repeat;
}
.auth-card-heading { margin-bottom: 24px; text-align: center; }
.auth-card-ornament {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  width: 138px;
  margin: 0 auto 13px;
  color: #ffdb83;
  font-size: 20px;
  line-height: 1;
  text-shadow: 0 1px #93632e, 0 0 13px #ffc87382;
}
.auth-card-ornament::before,
.auth-card-ornament::after {
  height: 1px;
  flex: 1;
  content: '';
  background: linear-gradient(90deg, transparent, #d5a458 69%, #f6d799);
}
.auth-card-ornament::after { transform: scaleX(-1); }
.auth-title {
  display: block;
  color: #fff0df;
  font: 700 clamp(32px, 3.7vw, 54px) / 1.18 var(--serif);
  letter-spacing: .09em;

}
.auth-description {
  display: block;
  margin-top: 9px;
  color: #d5c5da;
  font-size: 13px;
  line-height: 1.55;
  text-shadow: 0 1px 5px #08040d;
}
@media (max-width: 900px) {
  .auth-shell { --auth-header-height: 56px; }
  .auth-header-inner { width: calc(100% - 34px); }
  .auth-brand { gap: 9px; }
  .auth-home { min-height: 36px; gap: 5px; padding: 5px 10px; font-size: 13px; }
  .auth-tail {
    position: absolute;
    display: block;
    inset: 30% 0 0;
    overflow: hidden;
    -webkit-mask-image: linear-gradient(transparent, #000 30%);
    mask-image: linear-gradient(transparent, #000 30%);
  }
  .auth-tail::before, .auth-tail image {
    position: absolute;
    bottom: 0;
    width: 100%;
    height: 200%;
  }
  /* #ifdef H5 */
  .auth-tail::before {
    content: '';
    background: var(--auth-tail-image) 0 0 / 100% 100% no-repeat;
  }
  /* #endif */
  .auth-sky {
    inset: 8px auto auto 50%;
    width: clamp(320px, 100vw, 705px);
    height: auto;
    aspect-ratio: 2 / 3;
    transform: translateX(-50%);
    -webkit-mask-image: linear-gradient(#000 62%, transparent 100%);
    mask-image: linear-gradient(#000 62%, transparent 100%);
  }
  .auth-stage {
    display: block;
    width: min(100% - 32px, 452px);
    padding: clamp(68px, min(31vw, 21vh), 174px) 0 max(38px, env(safe-area-inset-bottom));
  }
  .auth-card { padding: clamp(20px, 6.2vw, 33px); border-radius: 15px; }
  .auth-card::before { inset: 5px; border-radius: 11px; }
  .auth-card::after { inset: 8px; border-radius: 8px; }
  .auth-card-heading { margin-bottom: 19px; }
  .auth-card-ornament { margin-bottom: 8px; }
}
@media (min-width:600px) and (max-width:900px) {
  .auth-stage { padding-top:min(120px,15vh); }
}
@media (max-width: 900px) and (max-height: 650px) {
  .auth-stage { padding-top:clamp(28px,8vh,64px); }
  .auth-card-heading { margin-bottom:14px; }
}
.auth-shell.above-keyboard .auth-stage {
  padding-top:18px;
  padding-bottom:calc(var(--keyboard-bottom, 0px) + 82px);
}
.auth-shell.above-keyboard :deep(.auth-submit) {
  position: fixed;
  z-index: 24;
  left: 16px;
  bottom: calc(var(--keyboard-bottom) + 8px);
  width: calc(100% - 32px);
}
/* #ifdef MP-WEIXIN */
.auth-mobile-header { position: sticky; top: 0; z-index: 2; background: var(--curtain); }
.auth-mobile-bar { display: flex; align-items: center; gap: 10px; margin-inline: 16px; min-height: 56px; }
.auth-mobile-bar .page-return { position: static; width: 44px; min-height: 44px; padding: 0; justify-content: center; }
.auth-mobile-bar .page-title { font-size: 23px; }
.auth-stage { padding-top: clamp(36px, 12vh, 100px); }
/* #endif */
</style>
