"""Strategy compiler - parses user code and produces an IR or live strategy object."""

import ast
import builtins
import importlib
import types
from typing import Any, Optional

from engine.strategy.ir import BaseStrategy, SMAStrategy


class CompilationResult:
    """Result of compiling a strategy."""

    def __init__(self):
        self.success: bool = False
        self.strategy: Optional[BaseStrategy] = None
        self.ir: Optional[dict[str, Any]] = None
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def add_error(self, msg: str) -> None:
        self.errors.append(msg)
        self.success = False

    def add_warning(self, msg: str) -> None:
        self.warnings.append(msg)


class StrategyCompiler:
    """Compiles user-written strategy source code into executable strategy objects."""

    # Disallowed imports and builtins for security
    BLOCKED_IMPORTS = {
        "os", "sys", "subprocess", "shutil", "pathlib",
        "socket", "http", "urllib", "requests", "ftplib",
        "ctypes", "importlib", "pickle", "shelve",
        "code", "codeop", "compile", "compileall",
    }

    BLOCKED_BUILTINS = {
        "exec", "eval", "compile", "__import__",
        "open", "input", "breakpoint",
    }

    ALLOWED_IMPORTS = {
        "numpy", "np", "pandas", "pd", "polars", "pl",
        "math", "statistics", "collections", "itertools",
        "functools", "dataclasses", "typing", "datetime",
        "scipy", "scipy.stats", "scipy.signal",
        "engine.strategy.ir",
        "engine.strategy.opening_long",
    }

    def compile_python(self, source_code: str, params: Optional[dict[str, Any]] = None) -> CompilationResult:
        """Compile Python strategy source code."""
        result = CompilationResult()

        # Step 1: Parse AST for safety checks
        try:
            tree = ast.parse(source_code)
        except SyntaxError as e:
            result.add_error(f"Syntax error at line {e.lineno}: {e.msg}")
            return result

        # Step 2: Security checks
        security_issues = self._check_security(tree)
        for issue in security_issues:
            result.add_error(f"Security violation: {issue}")
        if result.errors:
            return result

        # Step 3: Find strategy class
        strategy_classes = self._find_strategy_classes(tree)
        if not strategy_classes:
            result.add_error("No strategy class found. Define a class that inherits from BaseStrategy.")
            return result
        if len(strategy_classes) > 1:
            result.add_warning(f"Multiple strategy classes found: {strategy_classes}. Using the first one.")

        # Step 4: Execute in sandbox module
        try:
            strategy = self._execute_strategy(source_code, strategy_classes[0], params)
            result.strategy = strategy
            result.ir = strategy.to_ir()
            result.success = True
        except Exception as e:
            result.add_error(f"Execution error: {str(e)}")

        return result

    def compile_yaml(self, yaml_source: str, params: Optional[dict[str, Any]] = None) -> CompilationResult:
        """Compile YAML strategy definition."""
        result = CompilationResult()

        try:
            import yaml
            config = yaml.safe_load(yaml_source)
        except Exception as e:
            result.add_error(f"YAML parse error: {str(e)}")
            return result

        if not isinstance(config, dict):
            result.add_error("YAML must define a strategy configuration dictionary")
            return result

        # Build strategy from YAML config
        try:
            strategy_type = config.get("type", "sma_crossover")
            strategy_params = config.get("parameters", {})

            if params:
                strategy_params.update(params)

            if strategy_type == "sma_crossover":
                strategy = SMAStrategy(**strategy_params)
            else:
                result.add_error(f"Unknown strategy type: {strategy_type}")
                return result

            result.strategy = strategy
            result.ir = strategy.to_ir()
            result.ir["yaml_config"] = config
            result.success = True

        except Exception as e:
            result.add_error(f"Strategy construction error: {str(e)}")

        return result

    def compile(
        self,
        source_code: str,
        source_type: str = "python",
        params: Optional[dict[str, Any]] = None,
    ) -> CompilationResult:
        """Compile a strategy from source code."""
        if source_type == "python":
            return self.compile_python(source_code, params)
        elif source_type == "yaml":
            return self.compile_yaml(source_code, params)
        else:
            result = CompilationResult()
            result.add_error(f"Unsupported source type: {source_type}")
            return result

    def _check_security(self, tree: ast.AST) -> list[str]:
        """Check AST for security violations."""
        issues = []

        for node in ast.walk(tree):
            # Check imports
            if isinstance(node, ast.Import):
                for alias in node.names:
                    module_root = alias.name.split(".")[0]
                    if module_root in self.BLOCKED_IMPORTS:
                        issues.append(f"Import of '{alias.name}' is not allowed")

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    module_root = node.module.split(".")[0]
                    if module_root in self.BLOCKED_IMPORTS:
                        issues.append(f"Import from '{node.module}' is not allowed")

            # Check builtin calls
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    if node.func.id in self.BLOCKED_BUILTINS:
                        issues.append(f"Use of builtin '{node.func.id}' is not allowed")

        return issues

    def _find_strategy_classes(self, tree: ast.AST) -> list[str]:
        """Find class definitions that inherit from BaseStrategy."""
        classes = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                if "Strategy" in node.name:
                    classes.append(node.name)
                    continue
                for base in node.bases:
                    base_name = None
                    if isinstance(base, ast.Name):
                        base_name = base.id
                    elif isinstance(base, ast.Attribute):
                        base_name = base.attr

                    if base_name and "Strategy" in base_name:
                        classes.append(node.name)
                        break
        return classes

    def _execute_strategy(
        self,
        source_code: str,
        class_name: str,
        params: Optional[dict[str, Any]] = None,
    ) -> BaseStrategy:
        """Execute strategy source code and return the strategy instance."""
        # Create a sandbox module
        module = types.ModuleType("_strategy_sandbox")
        safe_builtins = {
            name: value
            for name, value in builtins.__dict__.items()
            if name not in self.BLOCKED_BUILTINS
        }
        safe_builtins["__import__"] = self._safe_import
        module.__dict__["__builtins__"] = safe_builtins

        # Add allowed imports
        import numpy
        import polars
        module.__dict__["numpy"] = numpy
        module.__dict__["np"] = numpy
        module.__dict__["polars"] = polars
        module.__dict__["pl"] = polars

        # Add strategy base classes
        from engine.strategy.ir import (
            AllocationFrame,
            BaseStrategy,
            CandidateEvaluation,
            CandidateGate,
            PlanTarget,
            SignalFrame,
            StrategyData,
            TradePlan,
            TradePlanFrame,
        )
        module.__dict__["BaseStrategy"] = BaseStrategy
        module.__dict__["SignalFrame"] = SignalFrame
        module.__dict__["AllocationFrame"] = AllocationFrame
        module.__dict__["StrategyData"] = StrategyData
        module.__dict__["TradePlan"] = TradePlan
        module.__dict__["TradePlanFrame"] = TradePlanFrame
        module.__dict__["PlanTarget"] = PlanTarget
        module.__dict__["CandidateGate"] = CandidateGate
        module.__dict__["CandidateEvaluation"] = CandidateEvaluation

        # Execute
        exec(source_code, module.__dict__)

        # Get the strategy class
        strategy_cls = module.__dict__.get(class_name)
        if strategy_cls is None:
            raise ValueError(f"Strategy class '{class_name}' not found after execution")

        # Instantiate with params
        return strategy_cls(**(params or {}))

    def _safe_import(
        self,
        name: str,
        globals: Optional[dict[str, Any]] = None,
        locals: Optional[dict[str, Any]] = None,
        fromlist: tuple[str, ...] = (),
        level: int = 0,
    ):
        """Allow import statements only for whitelisted modules."""
        del globals, locals

        if level != 0:
            raise ImportError("Relative imports are not allowed")

        module_root = name.split(".")[0]
        if name in self.BLOCKED_IMPORTS or module_root in self.BLOCKED_IMPORTS:
            raise ImportError(f"Import of '{name}' is not allowed")

        if not self._is_allowed_import(name, fromlist):
            raise ImportError(f"Import of '{name}' is not allowed")

        return importlib.import_module(name)

    def _is_allowed_import(self, name: str, fromlist: tuple[str, ...]) -> bool:
        """Return whether an import target is explicitly allowed."""
        if name in self.ALLOWED_IMPORTS:
            return True

        if not fromlist:
            return False

        return all(
            item != "*" and f"{name}.{item}" in self.ALLOWED_IMPORTS
            for item in fromlist
        )
