import operators
import transformers
from tcheckerpy.tools import tck_compare, tck_reach, tck_syntax

import argparse
import os.path
import lark
import lark.reconstruct
import csv
import random
import signal
import resource

def apply_mutation(ta_tree: lark.ParseTree, op: str, value: int, max_mutants: int) -> list[lark.ParseTree]:
    """
    Applies mutation operator to given TA.

    :param ta_tree: AST of TA to be mutated
    :param op: mutation operator to be used
    :param max_mutants: maximum number of mutations, drawn uniformly at random (-1 for all mutations)
    :return: list of mutations as AST
    """ 

    # mutate AST
    match op:
        case "change_event":
            return operators.change_event(ta_tree, max_mutants = max_mutants)
        case "change_constraint_cmp":
            return operators.change_constraint_cmp(ta_tree, max_mutants = max_mutants)
        case "change_constraint_clock":
            return operators.change_constraint_clock(ta_tree, max_mutants = max_mutants)
        case "decrease_constraint_constant":
            return operators.decrease_or_increase_constraint_constant(ta_tree, decrease_constant = True, value = value, max_mutants = max_mutants)
        case "increase_constraint_constant":
            return operators.decrease_or_increase_constraint_constant(ta_tree, decrease_constant = False, value = value, max_mutants = max_mutants)
        case "invert_committed_location":
            return operators.invert_urgent_or_committed_location(ta_tree, invert_committed = True, max_mutants = max_mutants)
        case "invert_reset":
            return operators.invert_reset(ta_tree, max_mutants = max_mutants)
        case "invert_urgent_location":
            return operators.invert_urgent_or_committed_location(ta_tree, invert_committed = False, max_mutants = max_mutants)
        case "negate_guard":
            return operators.negate_guard(ta_tree, max_mutants = max_mutants)
        case "add_location":
            return operators.add_location(ta_tree, max_mutants = max_mutants)
        case "add_transition":
            return operators.add_transition(ta_tree, max_mutants = max_mutants)
        case "change_transition_source":
            return operators.change_transition_source_or_target(ta_tree, change_source = True, max_mutants = max_mutants)
        case "change_transition_target":
            return operators.change_transition_source_or_target(ta_tree, change_source = False, max_mutants = max_mutants)
        case "remove_location":
            return operators.remove_location(ta_tree, max_mutants = max_mutants)
        case "remove_transition":
            return operators.remove_transition(ta_tree, max_mutants = max_mutants)
        case "add_sync":
            return operators.add_sync(ta_tree, max_mutants = max_mutants)
        case "add_sync_constraint":
            return operators.add_sync_constraint(ta_tree, max_mutants = max_mutants)
        case "change_sync_event":
            return operators.change_sync_event(ta_tree, max_mutants = max_mutants)
        case "invert_sync_weakness":
            return operators.invert_sync_weakness(ta_tree, max_mutants = max_mutants)
        case "remove_sync":
            return operators.remove_sync(ta_tree, max_mutants = max_mutants)
        case "remove_sync_constraint":
            return operators.remove_sync_constraint(ta_tree, max_mutants = max_mutants)
        case _:
            raise ValueError("Unknown mutation operator.")

if "__main__" == __name__:

    op_choices = ["all",
                  "change_event",
                  "change_constraint_cmp", 
                  "change_constraint_clock", 
                  "decrease_constraint_constant",
                  "increase_constraint_constant",
                  "invert_committed_location",
                  "invert_reset",
                  "invert_urgent_location",
                  "negate_guard",
                  "add_location", 
                  "add_transition", 
                  "change_transition_source", 
                  "change_transition_target", 
                  "remove_location", 
                  "remove_transition",
                  "add_sync",
                  "add_sync_constraint",
                  "change_sync_event",
                  "invert_sync_weakness",
                  "remove_sync",
                  "remove_sync_constraint"]

    # input
    parser = argparse.ArgumentParser()
    
    parser.add_argument(
        "--in_ta",
        type = str,
        required = True,
        help = "Timed automaton to be mutated. Must be .txt or .tck file in valid TChecker syntax."
    )
    parser.add_argument(
        "--out_dir",
        type = str,
        required = True,
        help = "Path to output directory for mutated TA files."
    )
    parser.add_argument(
        "--op",
        type = str,
        required = True,
        help = "Mutation operator to be used.",
        choices = op_choices
    )
    parser.add_argument(
        "--val",
        type = str,
        required = False,
        help = "Value to decrease/increase constants by (for operators decrease_constraint_constant and increase_constraint_constant). Must be positive integer. Default is 1." 
    )
    parser.add_argument(
        "--max_mutants",
        type = int,
        required = False,
        default = -1,
        help = "Maximum number of mutations per operator, drawn uniformly at random. Default is -1 (all mutations)."
    )
    parser.add_argument(
        "--seed",
        type = int,
        required = False,
        default = 0,
        help = "Seed for drawing the mutations at random (see --max_mutants). Default is 0."
    )

    args = parser.parse_args()
    in_file = args.in_ta
    out_dir = args.out_dir
    op = args.op
    max_mutants = args.max_mutants
    random.seed(args.seed)

    if(args.val):
        if(not(op == "decrease_constraint_constant" or op == "increase_constraint_constant" or op == "all")):
            raise Warning("Value argument is not needed for this operator and will be omitted.")
        value = args.val
    else:
        value = 1

    os.makedirs(out_dir, exist_ok=True)
    
    with open(in_file) as file:
        in_ta = file.read()

    # assert that input TA file does not contain syntax errors
    tck_syntax.check(in_ta)

    # parse input TA text file to AST
    ta_parser = lark.Lark.open("parsing/grammar.lark", __file__)
    ta_parser.options.maybe_placeholders = False
    in_ta_tree = ta_parser.parse(in_ta)

    # simplify complex expressions in AST
    in_ta_tree = transformers.SimplifyExpressions().transform(in_ta_tree)

    # create folder for bisimilar mutations
    bisimilar_mutations_folder = os.path.join(out_dir, "bisimilar_mutations")
    if not os.path.isdir(bisimilar_mutations_folder):
        os.makedirs(bisimilar_mutations_folder)

    # create log file for bisimilar mutations
    bisimilarity_log_file = open(os.path.join(bisimilar_mutations_folder, "bisimilarity_log.csv"), mode='w+', newline='')
    csv_writer = csv.writer(bisimilarity_log_file)
    csv_writer.writerow(["mutation", "result of bisimilarity check"])

    # the alarm in write_mutations (time limit for checking a mutation) raises a TimeoutError
    def raise_timeout_error(signum, frame):
        raise TimeoutError()
    signal.signal(signal.SIGALRM, raise_timeout_error)

    def write_mutations(mutations: list[lark.ParseTree], op: str) -> None:

        original_file_name = os.path.basename(in_file)[:-4]

        # limit the memory of this process and of TChecker, which tcheckerpy runs in a child process that inherits the limit,
        # to half of the physical memory: TChecker then stops with std::bad_alloc instead of being killed by the OOM killer
        memory_limit = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        resource.setrlimit(resource.RLIMIT_AS, (memory_limit, memory_limit))

        i = 0
        for mutation in mutations:
              
            file_name = f"{original_file_name}_mutation_{op}_{i}.tck"
            i = i + 1
            out_file = os.path.join(out_dir, file_name)

            # reconstruct TA text file from mutated AST
            reconstructor = lark.reconstruct.Reconstructor(ta_parser)
            out_ta = reconstructor.reconstruct(mutation)
            
            with open(out_file, "w") as file:
                file.write(out_ta)

            # assert that output TA file does not contain syntax errors
            tck_syntax.check(out_ta)

            # stop the checks after 9 hours: the alarm raises a TimeoutError,
            # and subprocess.run, with which tcheckerpy runs TChecker, then kills TChecker
            signal.alarm(9 * 60 * 60)
            try:
                tck_reach.reach(out_ta, tck_reach.Algorithm.COVREACH)

                # check whether mutation is bisimilar to original
                is_bisimilar_to_original, _, _ = tck_compare.compare(in_ta, out_ta)
            except TimeoutError:
                is_bisimilar_to_original = "timeout"
            except BaseException as error:
                # TChecker ran out of memory: std::bad_alloc at the memory limit, or killed (signal 9) by the OOM killer
                if("bad_alloc" in str(error) or "returncode: -9" in str(error)):
                    is_bisimilar_to_original = "out of memory"
                else:
                    # delete mutation if a check fails, e.g. because it is semantically faulty (i.e. there is an out-of-bounds array access/value)
                    os.remove(out_file)
                    i = i - 1
                    continue
            finally:
                signal.alarm(0)

            # log bisimilarity of mutation
            csv_writer.writerow([file_name, is_bisimilar_to_original])

            # move mutation into seperate folder if its check timed out or ran out of memory, or if it is bisimilar
            if(is_bisimilar_to_original == "timeout"):
                os.makedirs(os.path.join(out_dir, "timeout_mutations"), exist_ok=True)
                os.replace(out_file, os.path.join(out_dir, "timeout_mutations", file_name))
            elif(is_bisimilar_to_original == "out of memory"):
                os.makedirs(os.path.join(out_dir, "out_of_memory_mutations"), exist_ok=True)
                os.replace(out_file, os.path.join(out_dir, "out_of_memory_mutations", file_name))
            elif(is_bisimilar_to_original):
                os.replace(out_file, os.path.join(bisimilar_mutations_folder, file_name))

    # compute mutations
    if (op == "all"):
        ops = op_choices.copy()
        ops.remove("all")

        for operator in ops:
            mutations = apply_mutation(in_ta_tree, operator, value, max_mutants)
            write_mutations(mutations, operator)

    else:
        mutations = apply_mutation(in_ta_tree, op, value, max_mutants)
        write_mutations(mutations, op)

    bisimilarity_log_file.close()
