export type RestoreForm = {
	readonly file: File | null;
	readonly password: string;
	readonly confirm: string;
	readonly error: string | null;
	readonly valid: boolean;
	setFile: (file: File | null) => string | null;
	setPassword: (value: string) => void;
	setConfirm: (value: string) => void;
	toFormData: () => FormData;
	reset: () => void;
};

const MAX_BYTES = 200 * 1024 * 1024;

/**
 * Restore requires a file, the current password, and the literal RESTORE.
 *
 * The size cap is checked here so an oversized upload fails before it leaves
 * the browser; the server would reject it anyway, but only after transferring.
 */
export const backupForm = {
	restore(): RestoreForm {
		let file: File | null = null;
		let password = '';
		let confirm = '';
		let error: string | null = null;

		const isValid = () => Boolean(file) && password.length > 0 && confirm.trim().toUpperCase() === 'RESTORE';

		return {
			get file() {
				return file;
			},
			get password() {
				return password;
			},
			get confirm() {
				return confirm;
			},
			get error() {
				return error;
			},
			get valid() {
				return isValid();
			},

			setFile(next) {
				if (next && next.size > MAX_BYTES) {
					error = 'Maximum file size is 200 MB';
					file = null;
					return error;
				}
				error = null;
				file = next;
				return null;
			},

			setPassword(value) {
				password = value;
			},

			setConfirm(value) {
				confirm = value;
			},

			toFormData() {
				const form = new FormData();
				if (file) form.set('file', file);
				form.set('password', password);
				form.set('confirm', confirm.trim().toUpperCase());
				return form;
			},

			reset() {
				file = null;
				password = '';
				confirm = '';
				error = null;
			}
		};
	}
};

/** Indonesian text for the backend's restore failure stages. */
export const restoreStageText: Record<string, string> = {
	upload: 'Could not read the backup file. Select the file again.',
	integrity: 'The backup is corrupt or is not a valid database.',
	schema: 'The file is not a recognized Zen Tuyabot database.',
	version: 'This backup was created by a newer version. Update the app before restoring it.',
	swap: 'Could not replace the database. The existing database is intact.'
};
