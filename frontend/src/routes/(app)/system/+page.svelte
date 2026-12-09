<script lang="ts">
	import AuditTable from '#lib/components/audit-table.svelte';
	import HealthCards from '#lib/components/health-cards.svelte';
	import { Alert, AlertDescription, AlertTitle } from '#lib/components/ui/alert';
	import { Button } from '#lib/components/ui/button';
	import { Card, CardContent, CardHeader, CardTitle } from '#lib/components/ui/card';
	import { Input } from '#lib/components/ui/input';
	import { Label } from '#lib/components/ui/label';
	import { Skeleton } from '#lib/components/ui/skeleton';
	import { Switch } from '#lib/components/ui/switch';
	import { systemApi } from '#lib/api';
	import { ApiError } from '#lib/api/errors';
	import type { Health, Stats } from '#lib/api/types';
	import { format } from '#lib/format';
	import { auth } from '#lib/stores/auth.svelte';
	import { onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import { RotateCw } from '@lucide/svelte';

	let health = $state<Health | null>(null);
	let stats = $state<Stats | null>(null);
	let maintenance = $state(false);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let toggling = $state(false);
	let reason = $state('');
	let autoOff = $state(60);

	const canMaintenance = $derived(auth.can('manage_devices'));
	const canAudit = $derived(auth.can('monitoring'));

	async function load() {
		loading = true;
		error = null;

		// Read the flag independently so the toggle remains usable during a restore.
		try {
			maintenance = (await systemApi.maintenanceStatus()).maintenance;
		} catch {
			// Leave the previous value; the screen still renders.
		}

		const [healthResult, statsResult] = await Promise.allSettled([
			systemApi.health(),
			systemApi.stats()
		]);

		if (healthResult.status === 'fulfilled') health = healthResult.value;
		if (statsResult.status === 'fulfilled') stats = statsResult.value;

		const failures = [healthResult, statsResult].filter(
			(result) => result.status === 'rejected'
		) as PromiseRejectedResult[];
		// 503 during maintenance is expected, not an error worth a banner.
		const realFailures = failures.filter(
			(result) => !(result.reason instanceof ApiError && result.reason.isMaintenance)
		);
		if (realFailures.length) {
			error =
				realFailures[0].reason instanceof ApiError
					? realFailures[0].reason.detail
					: 'Could not load system status.';
		}

		loading = false;
	}

	async function toggleMaintenance(enabled: boolean) {
		toggling = true;
		try {
			const result = await systemApi.setMaintenance({
				enabled,
				reason: reason || undefined,
				auto_off_minutes: enabled ? autoOff : undefined
			});
			maintenance = result.maintenance;
			toast.success(enabled ? 'Maintenance enabled' : 'Maintenance disabled');
			await load();
		} catch (failure) {
			toast.error(failure instanceof ApiError ? failure.detail : 'Could not update maintenance mode');
		} finally {
			toggling = false;
		}
	}

	onMount(load);
</script>

<div class="space-y-4">
	<div class="flex flex-wrap items-center justify-between gap-2">
		<div>
			<h1 class="text-xl font-semibold">System</h1>
			<p class="text-sm text-muted-foreground">
				System health, database statistics, maintenance, and audit logs.
			</p>
		</div>
		<Button variant="outline" onclick={load} disabled={loading}>
			<RotateCw class="size-4" />
			Refresh
		</Button>
	</div>

	{#if error}
		<Alert variant="destructive">
			<AlertTitle>Could not load</AlertTitle>
			<AlertDescription>{error}</AlertDescription>
		</Alert>
	{:else}
		<HealthCards {health} loading={loading && !health} />
	{/if}

	{#if maintenance}
		<Alert>
			<AlertTitle>Maintenance is active</AlertTitle>
			<AlertDescription>
				Superadmin can continue using the dashboard and Telegram. The bot notifies active Telegram users when maintenance starts and ends.
			</AlertDescription>
		</Alert>
	{/if}

	<div class="grid gap-4 lg:grid-cols-2">
		<Card>
			<CardHeader><CardTitle class="text-base">Database statistics</CardTitle></CardHeader>
			<CardContent class="space-y-2 text-sm">
				{#if loading && !stats}
					{#each Array(4) as _}
						<div class="flex justify-between gap-4" aria-hidden="true">
							<Skeleton class="h-5 w-24" />
							<Skeleton class="h-5 w-16" />
						</div>
					{/each}
				{:else if stats}
					<div class="flex justify-between gap-4">
						<span class="text-muted-foreground">Path</span>
						<span class="truncate font-mono text-xs">{stats.database.path}</span>
					</div>
					<div class="flex justify-between">
						<span class="text-muted-foreground">Size</span>
						<span class="font-mono">{format.bytes(stats.database.size_bytes)}</span>
					</div>
					<div class="flex justify-between">
						<span class="text-muted-foreground">Schema version</span>
						<span class="font-mono">{stats.database.schema_version}</span>
					</div>
					<div class="flex justify-between">
						<span class="text-muted-foreground">Last backup</span>
						<span>{stats.backup.last ?? 'None yet'}</span>
					</div>
					<details class="pt-2">
						<summary class="cursor-pointer text-xs text-muted-foreground">Row counts</summary>
						<ul class="mt-1 space-y-1 text-xs">
							{#each Object.entries(stats.rows) as [table, count] (table)}
								<li class="flex justify-between">
									<span class="font-mono">{table}</span>
									<span class="tabular-nums">{count}</span>
								</li>
							{/each}
						</ul>
					</details>
				{:else}
					<p class="text-muted-foreground">Statistics are unavailable.</p>
				{/if}
			</CardContent>
		</Card>

		<Card>
			<CardHeader><CardTitle class="text-base">Maintenance</CardTitle></CardHeader>
			<CardContent class="space-y-3 text-sm">
				{#if canMaintenance && loading && !health}
					<div class="space-y-3" aria-hidden="true">
						<Skeleton class="h-5 w-16 rounded-full" />
						{#each Array(2) as _}
							<div class="space-y-1">
								<Skeleton class="h-4 w-28" />
								<Skeleton class="h-8 w-full" />
							</div>
						{/each}
					</div>
				{:else if canMaintenance}
					<div class="flex items-center gap-2">
						<Switch
							checked={maintenance}
							disabled={toggling}
							onCheckedChange={(checked) => toggleMaintenance(checked === true)}
						/>
						<span class="text-xs text-muted-foreground">
							{maintenance ? 'Active' : 'Inactive'}
						</span>
					</div>
					<div class="space-y-1">
						<Label for="maint-reason">Reason</Label>
						<Input id="maint-reason" bind:value={reason} placeholder="e.g. scheduled maintenance" />
					</div>
					<div class="space-y-1">
						<Label for="maint-auto">Auto-disable (minutes)</Label>
						<Input id="maint-auto" type="number" min="5" bind:value={autoOff} />
						<p class="text-xs text-muted-foreground">
							Automatically ends maintenance after this interval.
						</p>
					</div>
				{:else}
					<p class="text-muted-foreground">
						Your role cannot change maintenance mode.
					</p>
				{/if}
			</CardContent>
		</Card>
	</div>

	{#if canAudit}
		<Card>
			<CardHeader><CardTitle class="text-base">Audit log</CardTitle></CardHeader>
			<CardContent><AuditTable /></CardContent>
		</Card>
	{/if}
</div>
