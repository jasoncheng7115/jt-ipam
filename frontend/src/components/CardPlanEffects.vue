<script setup lang="ts">
/** 這次變更會發生什麼（dry_run 的結果）：新增、對應、改名、刪除、只解除關係的埠，與受影響的線。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NCheckbox } from "naive-ui";
import type { CardCable, CardPlan } from "@/api/deviceCards";

const props = defineProps<{ plan: CardPlan; deleteCables?: boolean; busy?: boolean }>();
const emit = defineEmits<{ (e: "update:deleteCables", v: boolean): void }>();
const { t } = useI18n();
const of = (act: string) => props.plan.ports.filter((p) => p.action === act).map((p) => p.name);
const wire = (c: CardCable) => [c.label, c.far && `→ ${c.far}`].filter(Boolean).join(" ");
const lines = computed(() => {
  const p = props.plan, out: { key: string; text: string }[] = [], add = (key: string, names: string[]) => { if (names.length) out.push({ key, text: t(`cards.fx_${key}`, { names: names.join(" / ") }) }); };
  add("create", of("create")); add("map", of("map"));
  add("rename", p.renamed.map((r) => `${r.from} → ${r.to}`));
  add("delete", p.released.filter((r) => r.action === "delete").map((r) => r.name));
  for (const why of ["cable", "peer", "integration", "existing"] as const) add(`keep_${why}`, p.released.filter((r) => r.reason === why).map((r) => r.name));
  return out;
});
const warns = computed(() => {
  const p = props.plan, out: string[] = [];
  if (p.name_kept.length) out.push(t("cards.warn_name_kept", { names: p.name_kept.join(" / ") }));
  if (p.connector_changed.length) out.push(t("cards.warn_connector", { names: p.connector_changed.join(" / ") }));
  return out;
});
/** 不再屬於這張卡、但接著線的埠 */
const wires = computed(() => props.plan.released.flatMap((r) => r.cables.map((c) => ({ id: `${r.port_id}${c.id}`, text: `${r.name}: ${wire(c)}` }))));
</script>

<template>
  <div class="cpe" data-testid="card-effects">
    <ul v-if="lines.length"><li v-for="l in lines" :key="l.key" :data-testid="`fx-${l.key}`">{{ l.text }}</li></ul>
    <div v-else class="cpe-none">{{ t("cards.fx_none") }}</div>
    <n-alert v-if="wires.length" :type="deleteCables ? 'error' : 'warning'" :title="t(deleteCables ? 'cards.cables_delete' : 'cards.cables_keep', { n: wires.length })" data-testid="card-cables">
      <ul><li v-for="w in wires" :key="w.id">{{ w.text }}</li></ul>
      <n-checkbox :checked="deleteCables" :disabled="busy" data-testid="card-delete-cables" @update:checked="(v: boolean) => emit('update:deleteCables', v)">{{ t("cards.delete_cables") }}</n-checkbox>
    </n-alert>
    <n-alert v-for="w in warns" :key="w" type="warning">{{ w }}</n-alert>
  </div>
</template>

<style scoped>
.cpe { display: grid; gap: 10px; }
.cpe ul { margin: 0; padding-left: 20px; }
.cpe li { overflow-wrap: anywhere; line-height: 1.7; }
.cpe-none { opacity: 0.65; }
</style>
