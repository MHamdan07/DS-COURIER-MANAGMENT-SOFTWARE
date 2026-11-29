import { useState, useRef, useEffect, useMemo, forwardRef } from 'react';
import { Calendar as CalendarIcon, Clock, ChevronLeft, ChevronRight, X } from 'lucide-react';
import { cn } from '@/lib/utils';
import { getAppSettings } from '@/lib/settings';

export interface DatePickerProps {
  id?: string;
  name?: string;
  value?: string;
  defaultValue?: string;
  onChange?: (e: { target: { name?: string; value: string } }) => void;
  showTime?: boolean;
  disabled?: boolean;
  required?: boolean;
  error?: boolean;
  placeholder?: string;
  className?: string;
  min?: string;
  max?: string;
}

/**
 * Parses YYYY-MM-DD or YYYY-MM-DDTHH:mm or ISO string into year, month (0-11), day, hour, minute.
 */
function parseValue(val?: string) {
  if (!val) return null;
  const match = val.trim().match(/^(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2}))?/);
  if (match) {
    return {
      year: parseInt(match[1], 10),
      month: parseInt(match[2], 10) - 1,
      day: parseInt(match[3], 10),
      hour: match[4] !== undefined ? parseInt(match[4], 10) : 0,
      minute: match[5] !== undefined ? parseInt(match[5], 10) : 0,
    };
  }
  const d = new Date(val);
  if (isNaN(d.getTime())) return null;
  return {
    year: d.getFullYear(),
    month: d.getMonth(),
    day: d.getDate(),
    hour: d.getHours(),
    minute: d.getMinutes(),
  };
}

/**
 * Formats parsed components into internal value (YYYY-MM-DD or YYYY-MM-DDTHH:mm).
 */
function toInternalString(year: number, month: number, day: number, hour: number, minute: number, showTime: boolean) {
  const pad = (n: number) => String(n).padStart(2, '0');
  const dateStr = `${year}-${pad(month + 1)}-${pad(day)}`;
  if (!showTime) return dateStr;
  return `${dateStr}T${pad(hour)}:${pad(minute)}`;
}

/**
 * Formats internal string into display string following company settings (DD/MM/YYYY, 12h/24h).
 */
export function formatDisplayDate(val?: string, showTime = false): string {
  if (!val) return '';
  const parsed = parseValue(val);
  if (!parsed) return val;

  const { dateFormat, timeFormat } = getAppSettings();
  const pad = (n: number) => String(n).padStart(2, '0');

  let datePart = `${pad(parsed.day)}/${pad(parsed.month + 1)}/${parsed.year}`;
  if (dateFormat === 'YYYY-MM-DD') {
    datePart = `${parsed.year}-${pad(parsed.month + 1)}-${pad(parsed.day)}`;
  } else if (dateFormat === 'MM/DD/YYYY') {
    datePart = `${pad(parsed.month + 1)}/${pad(parsed.day)}/${parsed.year}`;
  }

  if (!showTime) return datePart;

  let timePart = '';
  if (timeFormat === '24h') {
    timePart = `${pad(parsed.hour)}:${pad(parsed.minute)}`;
  } else {
    const hr12 = parsed.hour % 12 || 12;
    const ampm = parsed.hour >= 12 ? 'PM' : 'AM';
    timePart = `${pad(hr12)}:${pad(parsed.minute)} ${ampm}`;
  }

  return `${datePart} ${timePart}`;
}

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

const WEEKDAYS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'];

export const DatePicker = forwardRef<HTMLInputElement, DatePickerProps>(
  (
    {
      id,
      name,
      value: controlledValue,
      defaultValue,
      onChange,
      showTime = false,
      disabled = false,
      required = false,
      error = false,
      placeholder,
      className,
      min,
      max,
    },
    ref,
  ) => {
    const [internalValue, setInternalValue] = useState<string>(
      controlledValue !== undefined ? controlledValue : defaultValue || '',
    );
    const [isOpen, setIsOpen] = useState(false);

    useEffect(() => {
      if (controlledValue !== undefined) {
        setInternalValue(controlledValue || '');
      }
    }, [controlledValue]);

    const activeVal = controlledValue !== undefined ? controlledValue : internalValue;
    const parsed = useMemo(() => parseValue(activeVal), [activeVal]);

    const today = useMemo(() => {
      const now = new Date();
      return {
        year: now.getFullYear(),
        month: now.getMonth(),
        day: now.getDate(),
        hour: now.getHours(),
        minute: now.getMinutes(),
      };
    }, []);

    // Current view year & month in calendar
    const [viewYear, setViewYear] = useState<number>(parsed?.year ?? today.year);
    const [viewMonth, setViewMonth] = useState<number>(parsed?.month ?? today.month);

    // Selected time state for time picker
    const [selectedHour, setSelectedHour] = useState<number>(parsed?.hour ?? 9);
    const [selectedMinute, setSelectedMinute] = useState<number>(parsed?.minute ?? 0);

    useEffect(() => {
      if (parsed) {
        setViewYear(parsed.year);
        setViewMonth(parsed.month);
        setSelectedHour(parsed.hour);
        setSelectedMinute(parsed.minute);
      }
    }, [activeVal]);

    const containerRef = useRef<HTMLDivElement>(null);

    // Close on outside click or Escape
    useEffect(() => {
      if (!isOpen) return;
      function handleClickOutside(event: MouseEvent) {
        if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
          setIsOpen(false);
        }
      }
      function handleKeyDown(e: KeyboardEvent) {
        if (e.key === 'Escape') setIsOpen(false);
      }
      document.addEventListener('mousedown', handleClickOutside);
      document.addEventListener('keydown', handleKeyDown);
      return () => {
        document.removeEventListener('mousedown', handleClickOutside);
        document.removeEventListener('keydown', handleKeyDown);
      };
    }, [isOpen]);

    const updateValue = (newVal: string) => {
      if (controlledValue === undefined) {
        setInternalValue(newVal);
      }
      if (onChange) {
        onChange({ target: { name, value: newVal } });
      }
    };

    const handleSelectDay = (day: number) => {
      const hr = showTime ? selectedHour : 0;
      const minVal = showTime ? selectedMinute : 0;
      const newVal = toInternalString(viewYear, viewMonth, day, hr, minVal, showTime);
      updateValue(newVal);
      if (!showTime) {
        setIsOpen(false);
      }
    };

    const handleTimeChange = (hour: number, minute: number) => {
      setSelectedHour(hour);
      setSelectedMinute(minute);
      const day = parsed?.day ?? today.day;
      const y = parsed?.year ?? viewYear;
      const m = parsed?.month ?? viewMonth;
      const newVal = toInternalString(y, m, day, hour, minute, showTime);
      updateValue(newVal);
    };

    const handlePrevMonth = () => {
      if (viewMonth === 0) {
        setViewMonth(11);
        setViewYear((y) => y - 1);
      } else {
        setViewMonth((m) => m - 1);
      }
    };

    const handleNextMonth = () => {
      if (viewMonth === 11) {
        setViewMonth(0);
        setViewYear((y) => y + 1);
      } else {
        setViewMonth((m) => m + 1);
      }
    };

    const handleSelectToday = () => {
      setViewYear(today.year);
      setViewMonth(today.month);
      const newVal = toInternalString(today.year, today.month, today.day, today.hour, today.minute, showTime);
      updateValue(newVal);
      if (!showTime) setIsOpen(false);
    };

    const handleClear = () => {
      updateValue('');
      setIsOpen(false);
    };

    // Calculate calendar days
    const calendarDays = useMemo(() => {
      const firstDayOfMonth = new Date(viewYear, viewMonth, 1).getDay();
      // Adjust Sunday (0) to 7 for Monday start
      const startOffset = (firstDayOfMonth + 6) % 7;
      const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
      const prevMonthDays = new Date(viewYear, viewMonth, 0).getDate();

      const days: Array<{ day: number; isCurrentMonth: boolean; dateStr: string }> = [];

      // Preceding days
      for (let i = startOffset - 1; i >= 0; i--) {
        const d = prevMonthDays - i;
        days.push({ day: d, isCurrentMonth: false, dateStr: '' });
      }

      // Current month days
      for (let d = 1; d <= daysInMonth; d++) {
        const pad = (n: number) => String(n).padStart(2, '0');
        const dateStr = `${viewYear}-${pad(viewMonth + 1)}-${pad(d)}`;
        days.push({ day: d, isCurrentMonth: true, dateStr });
      }

      // Trailing days to fill 42 cells (6 rows) or 35 cells
      const totalCells = days.length > 35 ? 42 : 35;
      const remaining = totalCells - days.length;
      for (let d = 1; d <= remaining; d++) {
        days.push({ day: d, isCurrentMonth: false, dateStr: '' });
      }

      return days;
    }, [viewYear, viewMonth]);

    const { timeFormat } = getAppSettings();
    const is12h = timeFormat !== '24h';

    const displayStr = useMemo(() => {
      return formatDisplayDate(activeVal, showTime);
    }, [activeVal, showTime]);

    return (
      <div ref={containerRef} className={cn('relative w-full', className)}>
        {/* Hidden input for HTML form submissions */}
        <input
          ref={ref}
          type="hidden"
          id={id}
          name={name}
          value={activeVal}
          required={required}
          disabled={disabled}
        />

        {/* Visible Trigger Box */}
        <div
          role="button"
          tabIndex={disabled ? -1 : 0}
          onClick={() => {
            if (!disabled) setIsOpen(!isOpen);
          }}
          onKeyDown={(e) => {
            if (disabled) return;
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              setIsOpen(!isOpen);
            }
          }}
          className={cn(
            'flex h-9 w-full items-center justify-between rounded-lg border border-slate-200 bg-white px-3 text-sm text-brand-950 transition-colors duration-150',
            'focus:border-brand-400 focus:outline-none focus:ring-2 focus:ring-brand-500/15',
            disabled && 'cursor-not-allowed bg-slate-50 text-slate-400',
            error && 'border-rose-300 focus:border-rose-400 focus:ring-rose-500/15',
            !disabled && 'cursor-pointer hover:border-slate-300',
          )}
        >
          <span className={cn('truncate', !displayStr && 'text-slate-400')}>
            {displayStr || placeholder || (showTime ? 'DD/MM/YYYY HH:mm' : 'DD/MM/YYYY')}
          </span>
          <div className="flex items-center gap-1.5 text-slate-400">
            {activeVal && !disabled && !required && (
              <span
                role="button"
                tabIndex={0}
                onClick={(e) => {
                  e.stopPropagation();
                  handleClear();
                }}
                className="hover:text-slate-600 p-0.5"
                title="Clear"
              >
                <X size={13} />
              </span>
            )}
            {showTime ? <Clock size={15} /> : <CalendarIcon size={15} />}
          </div>
        </div>

        {/* Dropdown Calendar Popup */}
        {isOpen && (
          <div className="absolute left-0 top-full z-50 mt-1.5 w-[310px] rounded-xl border border-slate-200 bg-white p-3.5 shadow-xl ring-1 ring-black/5 animate-in fade-in-0 zoom-in-95 duration-100">
            {/* Header: Month & Year navigation */}
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <button
                type="button"
                onClick={handlePrevMonth}
                className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 transition-colors"
                aria-label="Previous month"
              >
                <ChevronLeft size={16} />
              </button>
              <div className="flex items-center gap-1.5 text-sm font-semibold text-slate-800">
                <span>{MONTHS[viewMonth]}</span>
                <span>{viewYear}</span>
              </div>
              <button
                type="button"
                onClick={handleNextMonth}
                className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 transition-colors"
                aria-label="Next month"
              >
                <ChevronRight size={16} />
              </button>
            </div>

            {/* Weekday Labels */}
            <div className="mt-2 grid grid-cols-7 text-center text-[11px] font-semibold text-slate-400">
              {WEEKDAYS.map((wd) => (
                <div key={wd} className="py-1">
                  {wd}
                </div>
              ))}
            </div>

            {/* Days Grid */}
            <div className="grid grid-cols-7 gap-1 text-center text-xs">
              {calendarDays.map((item, idx) => {
                if (!item.isCurrentMonth) {
                  return (
                    <div
                      key={idx}
                      className="py-1.5 text-slate-300 pointer-events-none"
                    >
                      {item.day}
                    </div>
                  );
                }

                const isSelected =
                  parsed &&
                  parsed.year === viewYear &&
                  parsed.month === viewMonth &&
                  parsed.day === item.day;

                const isToday =
                  today.year === viewYear &&
                  today.month === viewMonth &&
                  today.day === item.day;

                const isDisabled = Boolean(
                  (min && item.dateStr < min) || (max && item.dateStr > max),
                );

                return (
                  <button
                    key={idx}
                    type="button"
                    disabled={isDisabled}
                    onClick={() => handleSelectDay(item.day)}
                    className={cn(
                      'flex h-7 w-7 items-center justify-center rounded-lg mx-auto font-medium transition-colors',
                      isSelected
                        ? 'bg-brand-700 text-white font-semibold shadow-sm'
                        : isToday
                        ? 'border border-brand-500 text-brand-700 font-semibold'
                        : 'text-slate-700 hover:bg-slate-100',
                      isDisabled && 'opacity-30 cursor-not-allowed hover:bg-transparent',
                    )}
                  >
                    {item.day}
                  </button>
                );
              })}
            </div>

            {/* Time Selector Section for datetime */}
            {showTime && (
              <div className="mt-3 border-t border-slate-100 pt-3">
                <div className="flex items-center justify-between text-xs text-slate-600 mb-1.5">
                  <span className="flex items-center gap-1 font-medium text-slate-700">
                    <Clock size={13} className="text-slate-400" /> Time ({timeFormat})
                  </span>
                </div>
                <div className="flex items-center justify-center gap-2 text-sm">
                  {/* Hours */}
                  <select
                    value={
                      is12h
                        ? selectedHour % 12 || 12
                        : selectedHour
                    }
                    onChange={(e) => {
                      const val = parseInt(e.target.value, 10);
                      let newHr = val;
                      if (is12h) {
                        const isPM = selectedHour >= 12;
                        newHr = isPM ? (val === 12 ? 12 : val + 12) : (val === 12 ? 0 : val);
                      }
                      handleTimeChange(newHr, selectedMinute);
                    }}
                    className="h-8 rounded-md border border-slate-200 bg-white px-2 text-xs font-medium text-slate-800 focus:border-brand-500 focus:outline-none"
                  >
                    {is12h
                      ? Array.from({ length: 12 }, (_, i) => i + 1).map((h) => (
                          <option key={h} value={h}>
                            {String(h).padStart(2, '0')}
                          </option>
                        ))
                      : Array.from({ length: 24 }, (_, i) => i).map((h) => (
                          <option key={h} value={h}>
                            {String(h).padStart(2, '0')}
                          </option>
                        ))}
                  </select>
                  <span className="font-bold text-slate-400">:</span>
                  {/* Minutes */}
                  <select
                    value={selectedMinute}
                    onChange={(e) => {
                      const val = parseInt(e.target.value, 10);
                      handleTimeChange(selectedHour, val);
                    }}
                    className="h-8 rounded-md border border-slate-200 bg-white px-2 text-xs font-medium text-slate-800 focus:border-brand-500 focus:outline-none"
                  >
                    {Array.from({ length: 12 }, (_, i) => i * 5).map((m) => (
                      <option key={m} value={m}>
                        {String(m).padStart(2, '0')}
                      </option>
                    ))}
                  </select>

                  {/* AM/PM toggle if 12h */}
                  {is12h && (
                    <div className="flex rounded-md border border-slate-200 p-0.5 bg-slate-50 text-xs">
                      <button
                        type="button"
                        onClick={() => {
                          if (selectedHour >= 12) {
                            handleTimeChange(selectedHour - 12, selectedMinute);
                          }
                        }}
                        className={cn(
                          'rounded px-2 py-0.5 font-medium transition-colors',
                          selectedHour < 12
                            ? 'bg-white text-brand-800 shadow-sm'
                            : 'text-slate-500 hover:text-slate-800',
                        )}
                      >
                        AM
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          if (selectedHour < 12) {
                            handleTimeChange(selectedHour + 12, selectedMinute);
                          }
                        }}
                        className={cn(
                          'rounded px-2 py-0.5 font-medium transition-colors',
                          selectedHour >= 12
                            ? 'bg-white text-brand-800 shadow-sm'
                            : 'text-slate-500 hover:text-slate-800',
                        )}
                      >
                        PM
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Quick Actions Footer */}
            <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5 text-xs">
              <button
                type="button"
                onClick={handleSelectToday}
                className="text-brand-700 hover:text-brand-900 font-semibold"
              >
                {showTime ? 'Now' : 'Today'}
              </button>
              {showTime && (
                <button
                  type="button"
                  onClick={() => setIsOpen(false)}
                  className="rounded-md bg-brand-700 px-3 py-1 text-white font-medium hover:bg-brand-800"
                >
                  Done
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    );
  },
);

DatePicker.displayName = 'DatePicker';
