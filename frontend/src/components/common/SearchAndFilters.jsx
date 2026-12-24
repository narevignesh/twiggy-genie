import { useId } from "react";
import { Search, SlidersHorizontal } from "lucide-react";

export function SearchBar({
  id,
  name = "search",
  value,
  onChange,
  placeholder = "Search restaurants, cuisines, or dishes...",
  onFilterClick,
}) {
  const generatedId = useId();
  const inputId = id || generatedId;

  return (
    <div className="d-flex align-items-center gap-2">
      <div className="tg-input-wrap flex-grow-1">
        <Search size={18} className="tg-input-icon" />
        <input
          id={inputId}
          name={name}
          type="search"
          autoComplete="off"
          className="tg-input tg-input--with-icon"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          aria-label={placeholder}
        />
      </div>
      {onFilterClick && (
        <button
          type="button"
          className="tg-icon-btn"
          onClick={onFilterClick}
          aria-label="Toggle filters"
          title="Filter options"
        >
          <SlidersHorizontal size={18} />
        </button>
      )}
    </div>
  );
}

export function FilterChips({ options, selected, onSelect }) {
  return (
    <div className="d-flex flex-wrap gap-2">
      {options.map((option) => {
        const isActive = selected === option.id;
        return (
          <button
            key={option.id}
            type="button"
            className={`tg-chip ${isActive ? "active" : ""}`}
            onClick={() => onSelect(option.id)}
          >
            {option.dot && <span className={`tg-diet-mark tg-diet-mark--${option.dot}`} />}
            <span>{option.label}</span>
          </button>
        );
      })}
    </div>
  );
}
