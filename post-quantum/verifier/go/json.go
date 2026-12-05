// Strict JSON parser and AMC-JSON canonical serialiser (RFC 8785 restricted profile, PQR-3 sec. 4).
// Written from the specification, independently of Python's json module.
package main

import (
	"bytes"
	"errors"
	"fmt"
	"sort"
	"strconv"
	"unicode/utf8"
)

// Obj is a JSON object that remembers key order (only for iteration; canonical output sorts keys).
type Obj struct {
	Keys []string
	M    map[string]any
}

func (o *Obj) Get(k string) (any, bool) {
	if o == nil {
		return nil, false
	}
	v, ok := o.M[k]
	return v, ok
}

type bigNum string // integer outside int64: never canonical

const maxDepth = 900
const maxSafe = int64(1)<<53 - 1

type parser struct {
	b     []byte
	i     int
	depth int
}

var errJSON = errors.New("json")

func jerr(f string, a ...any) error { return fmt.Errorf("%w: "+f, append([]any{errJSON}, a...)...) }

// ParseStrict: UTF-8; no duplicate keys; integers only (no fraction/exponent); no NaN/Infinity; no lone surrogates;
// no raw control characters in strings; nothing but whitespace after the value.
func ParseStrict(b []byte) (any, error) {
	if !utf8.Valid(b) {
		return nil, jerr("invalid UTF-8")
	}
	p := &parser{b: b}
	p.ws()
	v, err := p.value()
	if err != nil {
		return nil, err
	}
	p.ws()
	if p.i != len(p.b) {
		return nil, jerr("extra data")
	}
	return v, nil
}

func (p *parser) ws() {
	for p.i < len(p.b) && (p.b[p.i] == ' ' || p.b[p.i] == '\t' || p.b[p.i] == '\n' || p.b[p.i] == '\r') {
		p.i++
	}
}

func (p *parser) value() (any, error) {
	if p.i >= len(p.b) {
		return nil, jerr("unexpected end")
	}
	switch c := p.b[p.i]; {
	case c == '{':
		return p.object()
	case c == '[':
		return p.array()
	case c == '"':
		return p.str()
	case c == 't' && bytes.HasPrefix(p.b[p.i:], []byte("true")):
		p.i += 4
		return true, nil
	case c == 'f' && bytes.HasPrefix(p.b[p.i:], []byte("false")):
		p.i += 5
		return false, nil
	case c == 'n' && bytes.HasPrefix(p.b[p.i:], []byte("null")):
		p.i += 4
		return nil, nil
	case c == '-' || (c >= '0' && c <= '9'):
		return p.number()
	}
	return nil, jerr("unexpected character at %d", p.i)
}

func (p *parser) object() (any, error) {
	p.depth++
	if p.depth > maxDepth {
		return nil, jerr("nesting too deep")
	}
	defer func() { p.depth-- }()
	p.i++
	o := &Obj{M: map[string]any{}}
	p.ws()
	if p.i < len(p.b) && p.b[p.i] == '}' {
		p.i++
		return o, nil
	}
	for {
		p.ws()
		if p.i >= len(p.b) || p.b[p.i] != '"' {
			return nil, jerr("expected key")
		}
		k, err := p.str()
		if err != nil {
			return nil, err
		}
		ks := k.(string)
		if _, dup := o.M[ks]; dup {
			return nil, jerr("duplicate key %s", ks)
		}
		p.ws()
		if p.i >= len(p.b) || p.b[p.i] != ':' {
			return nil, jerr("expected ':'")
		}
		p.i++
		p.ws()
		v, err := p.value()
		if err != nil {
			return nil, err
		}
		o.Keys = append(o.Keys, ks)
		o.M[ks] = v
		p.ws()
		if p.i < len(p.b) && p.b[p.i] == ',' {
			p.i++
			continue
		}
		if p.i < len(p.b) && p.b[p.i] == '}' {
			p.i++
			return o, nil
		}
		return nil, jerr("expected ',' or '}'")
	}
}

func (p *parser) array() (any, error) {
	p.depth++
	if p.depth > maxDepth {
		return nil, jerr("nesting too deep")
	}
	defer func() { p.depth-- }()
	p.i++
	a := []any{}
	p.ws()
	if p.i < len(p.b) && p.b[p.i] == ']' {
		p.i++
		return a, nil
	}
	for {
		p.ws()
		v, err := p.value()
		if err != nil {
			return nil, err
		}
		a = append(a, v)
		p.ws()
		if p.i < len(p.b) && p.b[p.i] == ',' {
			p.i++
			continue
		}
		if p.i < len(p.b) && p.b[p.i] == ']' {
			p.i++
			return a, nil
		}
		return nil, jerr("expected ',' or ']'")
	}
}

func hex4(b []byte) (rune, bool) {
	if len(b) < 4 {
		return 0, false
	}
	v, err := strconv.ParseUint(string(b[:4]), 16, 32)
	return rune(v), err == nil
}

func (p *parser) str() (any, error) {
	p.i++
	var sb []byte
	for {
		if p.i >= len(p.b) {
			return nil, jerr("unterminated string")
		}
		c := p.b[p.i]
		switch {
		case c == '"':
			p.i++
			return string(sb), nil
		case c < 0x20:
			return nil, jerr("control character in string")
		case c == '\\':
			if p.i+1 >= len(p.b) {
				return nil, jerr("bad escape")
			}
			e := p.b[p.i+1]
			p.i += 2
			switch e {
			case '"', '\\', '/':
				sb = append(sb, e)
			case 'b':
				sb = append(sb, '\b')
			case 'f':
				sb = append(sb, '\f')
			case 'n':
				sb = append(sb, '\n')
			case 'r':
				sb = append(sb, '\r')
			case 't':
				sb = append(sb, '\t')
			case 'u':
				r, ok := hex4(p.b[p.i:])
				if !ok {
					return nil, jerr("bad \\u escape")
				}
				p.i += 4
				if r >= 0xD800 && r <= 0xDBFF {
					if p.i+6 <= len(p.b) && p.b[p.i] == '\\' && p.b[p.i+1] == 'u' {
						r2, ok2 := hex4(p.b[p.i+2:])
						if ok2 && r2 >= 0xDC00 && r2 <= 0xDFFF {
							p.i += 6
							r = 0x10000 + (r-0xD800)<<10 + (r2 - 0xDC00)
							sb = utf8.AppendRune(sb, r)
							continue
						}
					}
					return nil, jerr("lone surrogate")
				}
				if r >= 0xDC00 && r <= 0xDFFF {
					return nil, jerr("lone surrogate")
				}
				sb = utf8.AppendRune(sb, r)
			default:
				return nil, jerr("bad escape")
			}
		default:
			sb = append(sb, c)
			p.i++
		}
	}
}

func (p *parser) number() (any, error) {
	s := p.i
	if p.b[p.i] == '-' {
		p.i++
	}
	if p.i >= len(p.b) {
		return nil, jerr("bad number")
	}
	if p.b[p.i] == '0' {
		p.i++
	} else if p.b[p.i] >= '1' && p.b[p.i] <= '9' {
		for p.i < len(p.b) && p.b[p.i] >= '0' && p.b[p.i] <= '9' {
			p.i++
		}
	} else {
		return nil, jerr("bad number")
	}
	if p.i < len(p.b) && (p.b[p.i] == '.' || p.b[p.i] == 'e' || p.b[p.i] == 'E') {
		return nil, jerr("float")
	}
	t := string(p.b[s:p.i])
	v, err := strconv.ParseInt(t, 10, 64)
	if err != nil {
		return bigNum(t), nil
	}
	return v, nil
}

// Canon serialises v as AMC-JSON. Errors for values outside the restricted space.
func Canon(v any) ([]byte, error) {
	var b bytes.Buffer
	if err := canon(&b, v); err != nil {
		return nil, err
	}
	return b.Bytes(), nil
}

func canon(b *bytes.Buffer, v any) error {
	switch x := v.(type) {
	case nil:
		b.WriteString("null")
	case bool:
		if x {
			b.WriteString("true")
		} else {
			b.WriteString("false")
		}
	case int64:
		if x > maxSafe || x < -maxSafe {
			return jerr("integer out of range")
		}
		b.WriteString(strconv.FormatInt(x, 10))
	case int:
		return canon(b, int64(x))
	case bigNum:
		return jerr("integer out of range")
	case string:
		writeStr(b, x)
	case []any:
		b.WriteByte('[')
		for i, e := range x {
			if i > 0 {
				b.WriteByte(',')
			}
			if err := canon(b, e); err != nil {
				return err
			}
		}
		b.WriteByte(']')
	case *Obj:
		keys := append([]string(nil), x.Keys...)
		for _, k := range keys {
			for i := 0; i < len(k); i++ {
				if k[i] >= 0x80 {
					return jerr("non-ASCII object key")
				}
			}
		}
		sort.Strings(keys)
		b.WriteByte('{')
		for i, k := range keys {
			if i > 0 {
				b.WriteByte(',')
			}
			writeStr(b, k)
			b.WriteByte(':')
			if err := canon(b, x.M[k]); err != nil {
				return err
			}
		}
		b.WriteByte('}')
	default:
		return jerr("unsupported type %T", v)
	}
	return nil
}

func writeStr(b *bytes.Buffer, s string) {
	b.WriteByte('"')
	for i := 0; i < len(s); i++ {
		c := s[i]
		switch c {
		case '"':
			b.WriteString(`\"`)
		case '\\':
			b.WriteString(`\\`)
		case '\b':
			b.WriteString(`\b`)
		case '\f':
			b.WriteString(`\f`)
		case '\n':
			b.WriteString(`\n`)
		case '\r':
			b.WriteString(`\r`)
		case '\t':
			b.WriteString(`\t`)
		default:
			if c < 0x20 {
				fmt.Fprintf(b, `\u%04x`, c)
			} else {
				b.WriteByte(c)
			}
		}
	}
	b.WriteByte('"')
}
