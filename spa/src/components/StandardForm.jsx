import { Box, MenuItem, TextField } from '@mui/material';
import {
  RECORDING_TYPES, PLOT_STYLES, DEFAULT_PLOT_INFO, DEFAULT_EQUIP_INFO,
} from '../config/testRecords.js';

export const GRID = { display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 2 };
const SHRINK = { inputLabel: { shrink: true } };

/** Standard's six fields. records: the test records, as the engine lists them. */
export default function StandardForm({ values, onChange, disabled, records }) {
  const set = (key) => (e) => onChange({ ...values, [key]: e.target.value });
  const field = { size: 'small', fullWidth: true, disabled };

  return (
    <Box sx={GRID}>
      <TextField {...field} label="Plot Info (Title)" placeholder={DEFAULT_PLOT_INFO} value={values.plotInfo}
        onChange={set('plotInfo')} autoComplete="off" slotProps={SHRINK} />
      <TextField {...field} label="Equipment Info" placeholder={DEFAULT_EQUIP_INFO} value={values.equipInfo}
        onChange={set('equipInfo')} slotProps={SHRINK} />
      <TextField {...field} select label="Test Record" value={values.testRecord} onChange={set('testRecord')}>
        {records.map((r) => <MenuItem key={r.value} value={r.value}>{r.label}</MenuItem>)}
      </TextField>
      <TextField {...field} select label="Recording Type" value={values.recordingType} onChange={set('recordingType')}>
        {RECORDING_TYPES.map((r) => <MenuItem key={r.value} value={r.value}>{r.label}</MenuItem>)}
      </TextField>
      <TextField {...field} select label="Plot Style" value={values.plotStyle} onChange={set('plotStyle')}>
        {PLOT_STYLES.map((s) => <MenuItem key={s.value} value={s.value}>{s.label}</MenuItem>)}
      </TextField>
      <TextField {...field} label="Author" placeholder="Author Name" value={values.author}
        onChange={set('author')} autoComplete="off" slotProps={SHRINK} />
    </Box>
  );
}
