<template>
  <view class="tarot-scenery">
    <!-- #ifdef H5 -->
    <picture class="salon-landscape">
      <source media="(max-width: 767px)" srcset="/static/h5/tarot/observatory-mobile.webp" />
      <img src="/static/h5/tarot/observatory.webp" alt="" />
    </picture>
    <!-- #endif -->
    <!-- #ifdef MP-WEIXIN -->
    <image class="salon-landscape" src="/static/mp-weixin/tarot/observatory.webp" mode="aspectFill" webp />
    <!-- #endif -->
  </view>
</template>

<style scoped>
.tarot-scenery, .salon-landscape { position: absolute; inset: 0; width: 100%; height: 100%; }
.salon-landscape img { display: block; width: 100%; height: 100%; object-fit: cover; }
.tarot-scenery::after { content: ''; position: absolute; inset: 0; background: linear-gradient(180deg, #120a1c22, #120a1c04 52%, #120a1c49); }
</style>
