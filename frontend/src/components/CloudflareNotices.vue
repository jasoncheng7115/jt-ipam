<script setup lang="ts">
/**
 * 每個 Cloudflare 整合讀不讀得到這一類資料：權限是選用的，沒給就明講要加什麼，而不是顯示成「沒有」。
 * `section` 是文案所在的區段（cf_tunnel／cf_access／cf_zone），代碼相同、講的權限不同。
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert } from "naive-ui";
import type { CfFeature, CfZoneFeature } from "@/api/cloudflare";
import { featureNotice, missingZoneParts } from "@/utils/cloudflareZones";
import { srvText } from "@/utils/wsError";

const props = defineProps<{ section: "cf_tunnel" | "cf_access" | "cf_zone"; servers: { id: string; name: string; feature: CfFeature | null }[] }>();
const { t } = useI18n();

interface Shown { id: string; type: "info" | "warning"; text: string; details: string[] }
const reason = (p: { code?: string; [k: string]: unknown }) => srvText({ code: p.code, params: p }, p.code ?? "");
function shown(s: { id: string; name: string; feature: CfFeature | null }): Shown | null {
  const f = s.feature;
  const details = (f?.problems ?? []).map((p) => t("cf_tunnel.item_reason", { item: p.what ?? "", reason: reason(p) }));
  const missing = props.section === "cf_zone" && f?.ok ? missingZoneParts(f as CfZoneFeature) : [];
  if (missing.length) {
    return { id: s.id, type: "warning", details, text: missing.map((m) => t(`cf_zone.denied_${m}`, { name: s.name })).join(" ") };
  }
  const n = featureNotice(s.name, f, t("cf_tunnel.list_sep"));
  if (!n) return null;
  return { id: s.id, type: n.type, details,
           text: n.code ? t("cf_tunnel.item_reason", { item: s.name, reason: reason({ ...f, code: n.code }) }) : t(`${props.section}.${n.key}`, n.params) };
}
const list = computed(() => props.servers.map(shown).filter((n): n is Shown => !!n));
</script>

<template>
  <n-alert v-for="n in list" :key="n.id" :type="n.type" :bordered="false" size="small" class="cf-notice"
           :data-testid="`${section.replace('_', '-')}-notice`">
    {{ n.text }}
    <ul v-if="n.details.length" class="details"><li v-for="d in n.details" :key="d">{{ d }}</li></ul>
  </n-alert>
</template>

<style scoped>
.cf-notice { margin-bottom: 10px; }
.details { margin: 4px 0 0; padding-left: 18px; font-size: 12.5px; opacity: .85; }
</style>
