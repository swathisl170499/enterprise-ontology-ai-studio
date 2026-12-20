"""Bounded CSV/XLSX mapping into an explicitly selected ontology type."""
import base64
import csv
import io
import math
import zipfile
from openpyxl import load_workbook
from .catalog import registry
from .models import Dataset,Entity

MAX_FILE=5*1024*1024
MAX_ROWS=10000

def convert(request):
    try: raw=base64.b64decode(request.content_base64,validate=True)
    except ValueError as exc: raise ValueError("Invalid base64 file") from exc
    if len(raw)>MAX_FILE: raise ValueError("File exceeds 5 MiB")
    types,_=registry()
    if request.entity_type not in types: raise ValueError("Unknown entity type")
    fields=types[request.entity_type]
    if set(request.mapping)!=set(fields): raise ValueError("Map every ontology field exactly once")
    if request.format=="csv":
        rows=csv.reader(io.StringIO(raw.decode("utf-8-sig")))
        workbook=None
    else:
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                if sum(x.file_size for x in archive.infolist())>32*1024*1024:
                    raise ValueError("Expanded workbook exceeds limit")
            workbook=load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)
            sheet=workbook.active
            if (sheet.max_row or 0)>MAX_ROWS+1 or (sheet.max_column or 0)>256:
                workbook.close()
                raise ValueError("Workbook dimensions exceed limits")
            rows=sheet.iter_rows(values_only=False,max_col=min(sheet.max_column or 256,256),
                                 max_row=min(sheet.max_row or MAX_ROWS+1,MAX_ROWS+1))
        except (zipfile.BadZipFile,KeyError) as exc: raise ValueError("Invalid workbook") from exc
    try:
        header=next(rows,None)
        if header is None: raise ValueError("Empty file")
        header=[str(getattr(v,"value",v) or "").strip() for v in header]
        if len(set(header))!=len(header): raise ValueError("Duplicate column names")
        needed={request.id_column,request.label_column,*request.mapping.values()}
        if not needed.issubset(header): raise ValueError("Mapped source column not found")
        index={name:i for i,name in enumerate(header)}
        entities=[]
        for row in rows:
            if len(entities)>=MAX_ROWS: raise ValueError("Too many rows")
            if any(getattr(v,"data_type",None)=="f" for v in row): raise ValueError("Formula cells are not accepted")
            values=[getattr(v,"value",v) for v in row]
            if not any(v is not None and str(v).strip() for v in values): continue
            def cell(column):
                i=index[column]
                return values[i] if i<len(values) else None
            attrs={}
            for field,column in request.mapping.items():
                value=cell(column)
                if value is None: raise ValueError(f"Missing value for {column}")
                if fields[field]=="number":
                    try: value=float(value)
                    except (ValueError,TypeError) as exc: raise ValueError(f"Invalid number in {column}") from exc
                    if not math.isfinite(value): raise ValueError("Non-finite number")
                else: value=str(value)
                attrs[field]=value
            entities.append(Entity(id=str(cell(request.id_column) or ""),type=request.entity_type,
                label=str(cell(request.label_column) or ""),attributes=attrs))
        return Dataset(id=request.id,name=request.name,entities=entities,relations=[])
    finally:
        if workbook: workbook.close()
