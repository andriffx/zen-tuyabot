<script lang="ts">
	import { Alert, AlertDescription, AlertTitle } from '#lib/components/ui/alert';
	import { Badge } from '#lib/components/ui/badge';
	import { Button } from '#lib/components/ui/button';
	import { Skeleton } from '#lib/components/ui/skeleton';
	import {
		Table,
		TableBody,
		TableCell,
		TableHead,
		TableHeader,
		TableRow
	} from '#lib/components/ui/table';
	import RestoreDialog from '#lib/components/restore-dialog.svelte';
	import { backupApi } from '#lib/api';
	import { ApiError } from '#lib/api/errors';
	import type { BackupRun } from '#lib/api/types';
	import { format } from '#lib/format';
	import { auth } from '#lib/stores/auth.svelte';
	import { onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import { DatabaseBackup, Download, RefreshCw } from '@lucide/svelte';

	let backups = $state<BackupRun[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let busyId = $state<number | null>(null);
	let creating = $state(false);
	let restoreOpen = $state(false);

	const canCreate = $derived(auth.can('manage_devices'));
	const canRestore = $derived(auth.can('manage_devices'));

	async function load() {
		loading = true;
		error = null;
		try {
			backups = (await backupApi.list()).backups;
		} catch (failure) {
			error = failure instanceof ApiError ? failure.detail : 'Could not load backups.';
		} finally {
			loading = false;
		}
	}

	async function create() {
		creating = true;
		try {
			const result = await backupApi.create();
			toast.success(`Backup created: ${result.filename}`);
			await load();
		} catch (failure) {
			toast.error(failure instanceof ApiError ? failure.detail : 'Could not create a backup');
		} finally {
			creating = false;
		}
	}

	async function download(run: BackupRun) {
		busyId = run.id;
		try {
			await backupApi.download(run.id, run.filename);
		} catch (failure) {
			toast.error(failure instanceof ApiError ? failure.detail : 'Could not download the backup');
		} finally {
			busyId = null;
		}
	}

	const kindLabel: Record<BackupRun['kind'], string> = {
		auto: 'automatic',
		manual: 'manual',
		pre_restore: 'pre-restore'
	};

	onMount(load);
</script>

<div class="space-y-4">
	<div class="flex flex-wrap items-center justify-between gap-2">
		<div>
			<h1 class="text-xl font-semibold">Backup</h1>
			<p class="text-sm text-muted-foreground">
				Backups contain the entire database, including sensitive data.
			</p>
		</div>
		<div class="flex gap-2">
			<Button variant="outline" onclick={load}><RefreshCw class="size-4" />Refresh</Button>
			{#if canCreate}
				<Button onclick={create} disabled={creating}>
					<DatabaseBackup class="size-4" />
					{creating ? 'Creating…' : 'Create backup'}
				</Button>
			{/if}
		</div>
	</div>

	{#if canRestore}
		<Alert>
			<AlertTitle>Restore available</AlertTitle>
			<AlertDescription class="flex flex-wrap items-center justify-between gap-2">
				<span>
					Restoring a backup replaces the database, enables maintenance mode, and ends all sessions.
				</span>
				<Button variant="destructive" size="sm" onclick={() => (restoreOpen = true)}>
					Restore…
				</Button>
			</AlertDescription>
		</Alert>
	{/if}

	{#if error}
		<Alert variant="destructive">
			<AlertTitle>Could not load</AlertTitle>
			<AlertDescription>{error}</AlertDescription>
		</Alert>
	{:else if loading}
		<Skeleton class="h-48 w-full rounded-xl" />
	{:else if backups.length === 0}
		<div class="rounded-lg border border-dashed p-10 text-center text-sm text-muted-foreground">
			No backups yet. Scheduled backups run at the interval set in Settings.
		</div>
	{:else}
		<div class="overflow-x-auto rounded-md border">
			<Table>
				<TableHeader>
					<TableRow>
						<TableHead>File</TableHead>
						<TableHead>Type</TableHead>
						<TableHead class="text-right">Size</TableHead>
						<TableHead>Created</TableHead>
						<TableHead class="text-right">Action</TableHead>
					</TableRow>
				</TableHeader>
				<TableBody>
					{#each backups as run (run.id)}
						<TableRow>
							<TableCell class="font-mono text-xs">{run.filename}</TableCell>
							<TableCell>
								<Badge variant={run.kind === 'pre_restore' ? 'outline' : 'secondary'}>
									{kindLabel[run.kind]}
								</Badge>
							</TableCell>
							<TableCell class="text-right font-mono">{format.bytes(run.size_bytes)}</TableCell>
							<TableCell class="text-xs">{format.dateTime(run.created_at)}</TableCell>
							<TableCell class="text-right">
								{#if canRestore}
									<Button
										size="sm"
										variant="outline"
										disabled={busyId === run.id}
										onclick={() => download(run)}
									>
										<Download class="size-4" />
										Download
									</Button>
								{:else}
									<span class="text-xs text-muted-foreground">Restore permission required</span>
								{/if}
							</TableCell>
						</TableRow>
					{/each}
				</TableBody>
			</Table>
		</div>
	{/if}
</div>

<RestoreDialog bind:open={restoreOpen} onRestored={load} />
