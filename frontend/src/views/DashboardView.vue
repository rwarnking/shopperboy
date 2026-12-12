<script setup lang="ts">
import { onMounted, ref } from "vue";
import { getInfo } from "../services/api";

const apiStatus = ref("Checking...");

onMounted(async () => {
  try {
    const info = await getInfo();
    apiStatus.value = `${info.name} v${info.version}`;
  } catch {
    apiStatus.value = "API unavailable";
  }
});
</script>

<template>
  <section>
    <p class="eyebrow">Household overview</p>
    <h1>Dashboard</h1>
    <div class="card-grid">
      <article class="card">
        <h2>Application status</h2>
        <p>{{ apiStatus }}</p>
      </article>
      <article class="card">
        <h2>Getting started</h2>
        <p>
          Foundation services are ready. Domain features arrive in later
          versions.
        </p>
      </article>
    </div>
  </section>
</template>
